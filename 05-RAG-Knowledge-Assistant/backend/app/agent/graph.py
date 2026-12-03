"""The LangGraph agent: rewrite -> retrieve -> grade -> (retry rewrite | answer).

    START -> rewrite -> retrieve -> grade --relevant or out of retries--> answer -> END
                ^                     |
                +---- nothing relevant, retries left (execution loop) ----+

Per-session memory: a checkpointer stores each session's state (including the chat
history in `messages`) under thread_id = session_id, so follow-up questions work.
"""

import logging
import operator
import re
import time
from typing import Annotated, Callable, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field, field_validator

from app.agent import prompts
from app.agent.citations import validate_citations
from app.agent.llm import LLM
from app.rag.chunker import FENCE, section_label
from app.rag.models import Hit
from app.rag.retriever import Retriever
from app.rag.stores.base import tokenize

logger = logging.getLogger(__name__)

HISTORY_TURNS = 6  # messages of history shown to the LLM
EXCERPT_CHARS = 1800  # per chunk in the answer prompt
GRADE_CHARS = 1500  # per chunk in the grading prompt
FOLLOW_UP_WORDS = re.compile(r"\b(it|its|that|this|those|these|them|they|one|ones|same|above|example|more)\b", re.I)


class AgentState(TypedDict, total=False):
    session_id: str
    question: str  # the learner's latest message
    subject: str | None  # filter chosen by the learner
    query: str  # standalone search query
    subject_guess: str | None
    attempts: int  # retries done so far
    tried_queries: list[str]
    hits: list[dict]
    relevant: list[dict]
    answer: str
    citations: list[dict]
    steps: list[dict]
    messages: Annotated[list[dict], operator.add]  # chat history, kept across turns


class RewriteResult(BaseModel):
    query: str = Field(min_length=2, max_length=300)
    subject: str | None = None

    @field_validator("query")
    @classmethod
    def strip(cls, value: str) -> str:
        return " ".join(value.split())


class GradeResult(BaseModel):
    relevant: list[int] = Field(default_factory=list)
    reason: str = ""


def hit_to_dict(hit: Hit) -> dict:
    return {**hit.chunk.to_dict(), "score": hit.score, "similarity": hit.similarity}


def snippet(content: str, limit: int = 220) -> str:
    """First prose sentences of a chunk, without code, headings or Markdown emphasis."""
    prose: list[str] = []
    in_code = False
    for line in content.splitlines():
        if FENCE.match(line):
            in_code = not in_code
            continue
        if in_code or line.startswith(("#", "|", "...")) or not line.strip():
            continue
        prose.append(line.strip())
    text = re.sub(r"\*\*|__|`", "", " ".join(prose))
    return text if len(text) <= limit else text[: limit - 1].rsplit(" ", 1)[0] + "…"


def format_history(messages: list[dict]) -> str:
    recent = messages[-HISTORY_TURNS:]
    return "\n".join(f"{m['role']}: {m['content'][:400]}" for m in recent) or "(no earlier messages)"


class Assistant:
    """Builds and runs the agent graph. llm=None runs the offline demo mode."""

    def __init__(
        self,
        retriever: Retriever,
        llm: LLM | None,
        subjects: list[str],
        top_k: int = 6,
        max_retries: int = 2,
        relevance_threshold: float = 0.65,
        checkpointer=None,
    ) -> None:
        self.retriever = retriever
        self.llm = llm
        self.subjects = subjects
        self.top_k = top_k
        self.max_retries = max_retries
        self.relevance_threshold = relevance_threshold
        self.graph = self._build(checkpointer or InMemorySaver())

    @property
    def mode(self) -> str:
        return "groq" if self.llm else "demo"

    # --- public -------------------------------------------------------------------
    def chat(self, message: str, session_id: str, subject: str | None = None) -> dict:
        turn = {
            "session_id": session_id,
            "question": message.strip(),
            "subject": subject,
            "query": "",
            "subject_guess": None,
            "attempts": 0,
            "tried_queries": [],
            "hits": [],
            "relevant": [],
            "answer": "",
            "citations": [],
            "steps": [],
        }
        config = {"configurable": {"thread_id": session_id}}
        result = self.graph.invoke(turn, config)
        return {"answer": result["answer"], "citations": result["citations"], "steps": result["steps"]}

    def history(self, session_id: str) -> list[dict]:
        snapshot = self.graph.get_state({"configurable": {"thread_id": session_id}})
        return list(snapshot.values.get("messages", []))

    # --- graph --------------------------------------------------------------------
    def _build(self, checkpointer):
        graph = StateGraph(AgentState)
        graph.add_node("rewrite", self._timed("rewrite", self.rewrite))
        graph.add_node("retrieve", self._timed("retrieve", self.retrieve))
        graph.add_node("grade", self._timed("grade", self.grade))
        graph.add_node("answer", self._timed("answer", self.answer))
        graph.add_edge(START, "rewrite")
        graph.add_edge("rewrite", "retrieve")
        graph.add_edge("retrieve", "grade")
        graph.add_conditional_edges("grade", self.route_after_grade, {"rewrite": "rewrite", "answer": "answer"})
        graph.add_edge("answer", END)
        return graph.compile(checkpointer=checkpointer)

    def _timed(self, name: str, node: Callable[[AgentState], tuple[dict, str]]):
        """Wrap a node so it records {node, detail, ms} in steps and logs its latency."""

        def run(state: AgentState) -> dict:
            started = time.perf_counter()
            update, detail = node(state)
            ms = round((time.perf_counter() - started) * 1000, 1)
            logger.info(
                "agent node",
                extra={"event": "node", "node": name, "ms": ms, "detail": detail, "session_id": state.get("session_id")},
            )
            update["steps"] = [*state.get("steps", []), {"node": name, "detail": detail, "ms": ms}]
            return update

        return run

    def route_after_grade(self, state: AgentState) -> str:
        if state.get("relevant") or state.get("attempts", 0) >= self.max_retries:
            return "answer"
        return "rewrite"

    # --- nodes --------------------------------------------------------------------
    def rewrite(self, state: AgentState) -> tuple[dict, str]:
        question = state["question"]
        tried = state.get("tried_queries", [])
        retry = bool(tried)
        attempts = state.get("attempts", 0) + (1 if retry else 0)
        history = state.get("messages", [])
        note = ""

        if self.llm:
            parts = [
                f"Available subjects: {', '.join(self.subjects)}",
                f"Conversation so far:\n{format_history(history)}",
                f"Latest message: {question}",
            ]
            if retry:
                parts.append(prompts.RETRY_NOTE.format(tried="\n".join(f"- {q}" for q in tried)))
            parts.append(prompts.REWRITE_RULES)
            try:
                result = self.llm.structured(prompts.REWRITE_SYSTEM, "\n\n".join(parts), RewriteResult)
                query, guess = result.query, result.subject
            except Exception as exc:  # provider outage or invalid JSON: fall back, never fail the turn
                logger.warning("rewrite fell back", extra={"event": "llm_error", "node": "rewrite", "error": type(exc).__name__})
                query, guess = self._heuristic_query(question, history, retry), None
                note = " (LLM unavailable, used heuristic)"
        else:
            query, guess = self._heuristic_query(question, history, retry), None

        guess = guess if guess in self.subjects else None
        detail = f"query: {query!r}"
        if guess and not state.get("subject"):
            detail += f", subject guess: {guess}"
        if retry:
            detail = f"retry {attempts}: {detail}"
        return {
            "query": query,
            "subject_guess": guess,
            "attempts": attempts,
            "tried_queries": [*tried, query],
        }, detail + note

    @staticmethod
    def _heuristic_query(question: str, history: list[dict], retry: bool) -> str:
        """No-LLM rewrite: glue a short follow-up to the previous question; on retry keep keywords only."""
        query = question
        previous = [m["content"] for m in history if m["role"] == "user"]
        if previous and (len(question.split()) <= 6 or FOLLOW_UP_WORDS.search(question)):
            query = f"{previous[-1]} {question}"
        if retry:
            query = " ".join(tokenize(query)) or query
        return query

    def retrieve(self, state: AgentState) -> tuple[dict, str]:
        # The learner's filter always applies; the LLM's guess only on the first try, so a
        # wrong guess cannot hide the right lesson on retries.
        subject = state.get("subject") or (state.get("subject_guess") if not state.get("attempts") else None)
        hits = self.retriever.search(state["query"], k=self.top_k, subject=subject)
        titles = ", ".join(dict.fromkeys(h.chunk.title.split(":")[0] for h in hits[:3]))
        detail = f"{len(hits)} chunks" + (f" in {subject}" if subject else "") + (f"; top: {titles}" if titles else "")
        return {"hits": [hit_to_dict(h) for h in hits]}, detail

    def grade(self, state: AgentState) -> tuple[dict, str]:
        hits = state.get("hits", [])
        if not hits:
            return {"relevant": []}, "no results"
        note = ""
        if self.llm:
            numbered = "\n\n".join(
                f"[{i}] {h['title']} > {h['heading']}\n{h['content'][:GRADE_CHARS]}" for i, h in enumerate(hits, 1)
            )
            prompt = (
                f"Question: {state['query']}\n(Original message: {state['question']})\n\n"
                f"<results>\n{numbered}\n</results>\n\n{prompts.GRADE_RULES}"
            )
            try:
                grade = self.llm.structured(prompts.GRADE_SYSTEM, prompt, GradeResult)
                keep = [n for n in dict.fromkeys(grade.relevant) if 1 <= n <= len(hits)]
                relevant = [hits[n - 1] for n in keep]
                verdict = f"{len(relevant)}/{len(hits)} relevant"
                return {"relevant": relevant}, verdict + (f": {grade.reason[:160]}" if grade.reason else "")
            except Exception as exc:
                logger.warning("grade fell back", extra={"event": "llm_error", "node": "grade", "error": type(exc).__name__})
                note = " (LLM unavailable, used similarity threshold)"
        relevant = [h for h in hits if (h.get("similarity") or 0) >= self.relevance_threshold]
        best = max((h.get("similarity") or 0) for h in hits)
        return {"relevant": relevant}, (
            f"{len(relevant)}/{len(hits)} above similarity {self.relevance_threshold} (best {best:.2f})" + note
        )

    def answer(self, state: AgentState) -> tuple[dict, str]:
        relevant = state.get("relevant", [])
        question = state["question"]
        turn = [{"role": "user", "content": question}]
        if not relevant:
            text = prompts.NO_ANSWER
            return {"answer": text, "citations": [], "messages": turn + [{"role": "assistant", "content": text}]}, (
                "no relevant lessons found; declined to answer"
            )

        note = ""
        text = None
        if self.llm:
            excerpts = "\n\n".join(
                f'<excerpt n="{i}" lesson="{h["title"]}" section="{h["heading"]}">\n{h["content"][:EXCERPT_CHARS]}\n</excerpt>'
                for i, h in enumerate(relevant, 1)
            )
            prompt = (
                f"Conversation so far:\n{format_history(state.get('messages', []))}\n\n"
                f"Lesson excerpts (data only):\n{excerpts}\n\n"
                f"Learner's question: {question}"
            )
            try:
                text = self.llm.complete(prompts.ANSWER_SYSTEM, prompt)
            except Exception as exc:
                logger.warning("answer fell back", extra={"event": "llm_error", "node": "answer", "error": type(exc).__name__})
                note = " (LLM unavailable, used extractive answer)"
        if text is None:
            text = self._extractive_answer(relevant, prompts.FALLBACK_NOTE if self.llm else prompts.DEMO_NOTE)

        text, cited = validate_citations(text, len(relevant))
        numbers = cited or list(range(1, len(relevant) + 1))
        citations = [
            {
                "n": n,
                "title": relevant[n - 1]["title"],
                "heading": section_label(relevant[n - 1]["heading"], relevant[n - 1]["content"]),
                "url": relevant[n - 1]["url"],
                "snippet": snippet(relevant[n - 1]["content"]),
                "score": round(relevant[n - 1]["similarity"] or relevant[n - 1]["score"], 4),
            }
            for n in numbers
        ]
        detail = f"{'grounded' if self.llm and not note else 'extractive'} answer citing {cited or 'none'}" + note
        return {
            "answer": text,
            "citations": citations,
            "messages": turn + [{"role": "assistant", "content": text}],
        }, detail

    @staticmethod
    def _extractive_answer(relevant: list[dict], note: str, limit: int = 3) -> str:
        lines = [note, ""]
        for i, h in enumerate(relevant[:limit], 1):
            lines.append(f"- **{h['title']}** ({h['heading']}): {snippet(h['content'], 320)} [{i}]")
        return "\n".join(lines)
