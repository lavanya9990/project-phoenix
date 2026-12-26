from types import SimpleNamespace

import pytest

from app.agents import fact_checker
from app.schemas import (
    Analysis,
    CheckedClaim,
    FactCheck,
    FinalReport,
    PlanItem,
    ResearchPlan,
    Source,
)
from app.services.llm_service import LLMService

SOURCE = Source(
    title="Clinic automation study",
    url="https://example.com/study",
    snippet="Clinics reduced no-shows with reminders.",
    research_question="Does automation reduce no-shows?",
)
ANALYSIS = Analysis(
    facts=["Reminders reduced no-shows."],
    interpretations=[],
    patterns=[],
    risks=[],
    opportunities=[],
)


@pytest.fixture
def fake_agents(monkeypatch, settings):
    """Replace every LLM/search call with deterministic fakes."""
    monkeypatch.setattr(
        "app.agents.planner.run",
        lambda topic, depth: ResearchPlan(
            title=topic,
            questions=[PlanItem(question=SOURCE.research_question, rationale="Core question")],
        ),
    )
    monkeypatch.setattr("app.agents.researcher.run", lambda plan, depth: ([SOURCE], []))
    monkeypatch.setattr("app.agents.analyst.run", lambda topic, sources: ANALYSIS)
    monkeypatch.setattr("app.agents.fact_checker.run", lambda analysis, sources: FactCheck(claims=[]))
    monkeypatch.setattr(
        "app.agents.writer.run",
        lambda topic, analysis, checked: FinalReport(
            title="Automation in clinics",
            executive_summary="Reminders help.",
            key_findings=["Fewer no-shows"],
            detailed_analysis="Details.",
            risks_and_limitations=["Small sample"],
            conclusion="Worth piloting.",
        ),
    )


def test_health(client) -> None:
    assert client.get("/health").json() == {"status": "healthy"}


def test_completed_research_is_persisted(client, fake_agents) -> None:
    response = client.post("/api/research", json={"topic": "Clinic automation", "research_depth": "quick"})

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "completed"
    assert body["plan"][0]["question"] == SOURCE.research_question
    assert body["final_report"].startswith("# Automation in clinics")
    assert f"[{SOURCE.title}]({SOURCE.url})" in body["final_report"]

    history = client.get("/api/research").json()
    assert [item["research_id"] for item in history] == [body["research_id"]]
    assert client.get(f"/api/research/{body['research_id']}").json()["status"] == "completed"


def test_missing_keys_produce_a_failed_record(client, monkeypatch, settings) -> None:
    monkeypatch.setattr(settings, "tavily_api_key", "")
    body = client.post("/api/research", json={"topic": "Clinic automation"}).json()

    assert body["status"] == "failed"
    assert "TAVILY_API_KEY" in body["error_message"]


def test_agent_failure_is_persisted(client, fake_agents, monkeypatch) -> None:
    def broken(plan, depth):
        raise RuntimeError("Tavily returned no usable sources")

    monkeypatch.setattr("app.agents.researcher.run", broken)
    body = client.post("/api/research", json={"topic": "Clinic automation"}).json()

    assert body["status"] == "failed"
    assert body["error_message"] == "Tavily returned no usable sources"


def test_delete_and_not_found(client, fake_agents) -> None:
    research_id = client.post("/api/research", json={"topic": "Clinic automation"}).json()["research_id"]

    assert client.delete(f"/api/research/{research_id}").status_code == 204
    assert client.get(f"/api/research/{research_id}").status_code == 404
    assert client.delete(f"/api/research/{research_id}").status_code == 404


def test_invalid_request_is_rejected(client) -> None:
    assert client.post("/api/research", json={"topic": "ai", "research_depth": "deep"}).status_code == 422
    assert client.post("/api/research", json={"topic": "valid topic", "research_depth": "huge"}).status_code == 422


def test_fact_checker_drops_invented_urls(monkeypatch, settings) -> None:
    invented = FactCheck(
        claims=[
            CheckedClaim(
                claim="Reminders reduced no-shows.",
                status="supported",
                explanation="Stated in the study.",
                source_urls=[SOURCE.url, "https://made-up.example/paper"],
            )
        ]
    )
    monkeypatch.setattr(
        "app.services.llm_service.LLMService.structured",
        lambda self, system, prompt, schema: invented,
    )

    result = fact_checker.run(ANALYSIS, [SOURCE])

    assert result.claims[0].source_urls == [SOURCE.url]


class FakeCompletions:
    """Stands in for Groq: returns the given answers one by one and records each call."""

    def __init__(self, answers: list[str]) -> None:
        self.answers = answers
        self.calls: list[dict] = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        message = SimpleNamespace(content=self.answers.pop(0))
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def make_llm(answers: list[str]) -> tuple[LLMService, FakeCompletions]:
    completions = FakeCompletions(answers)
    llm = LLMService.__new__(LLMService)
    llm.client = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    llm.model = "openai/gpt-oss-20b"
    return llm, completions


def test_broken_answer_is_retried_once() -> None:
    llm, completions = make_llm(['{"claims": [', '{"claims": []}'])
    assert llm.structured("s", "p", FactCheck).claims == []
    assert len(completions.calls) == 2
    assert completions.calls[0]["reasoning_effort"] == "low"


def test_two_broken_answers_give_a_clear_error() -> None:
    llm, completions = make_llm(["not json", '{"wrong": 1}'])
    with pytest.raises(RuntimeError, match="invalid structured output for FactCheck"):
        llm.structured("s", "p", FactCheck)
    assert len(completions.calls) == 2
