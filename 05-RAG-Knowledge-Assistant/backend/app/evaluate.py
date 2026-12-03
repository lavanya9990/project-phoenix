"""Measure retrieval quality on eval/questions.jsonl.

    python -m app.evaluate [--questions eval/questions.jsonl] [--verbose]

Uses the current index (run `python -m app.ingest` first). Metrics are at lesson level:
chunks are collapsed to their lesson in rank order, then
  hit@1  - the first lesson is an expected one
  hit@5  - an expected lesson is among the first five
  MRR    - mean of 1/rank of the first expected lesson (0 if not in the top 10)
"""

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path

from app.rag.retriever import Retriever

DEFAULT_QUESTIONS = Path(__file__).resolve().parents[1] / "eval" / "questions.jsonl"
MODES = ("vector", "keyword", "hybrid")
CHUNK_DEPTH = 40  # chunks fetched per question, enough for 10+ distinct lessons
MRR_CUTOFF = 10


@dataclass
class Scores:
    hit1: float
    hit5: float
    mrr: float


def load_questions(path: Path) -> list[dict]:
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def lesson_ranking(retriever: Retriever, question: str, mode: str) -> list[str]:
    hits = retriever.search(question, k=CHUNK_DEPTH, mode=mode)
    return list(dict.fromkeys(h.chunk.slug for h in hits))


def first_rank(ranking: list[str], expected: list[str]) -> int | None:
    for rank, slug in enumerate(ranking[:MRR_CUTOFF], start=1):
        if slug in expected:
            return rank
    return None


def score(ranks: list[int | None]) -> Scores:
    n = len(ranks) or 1
    return Scores(
        hit1=sum(1 for r in ranks if r == 1) / n,
        hit5=sum(1 for r in ranks if r and r <= 5) / n,
        mrr=sum(1 / r for r in ranks if r) / n,
    )


def evaluate(retriever: Retriever, questions: list[dict], verbose: bool = False) -> dict[str, dict[str, Scores]]:
    """Return {mode: {"all": Scores, "paraphrased": Scores}}."""
    results: dict[str, dict[str, Scores]] = {}
    for mode in MODES:
        ranks, para_ranks = [], []
        for item in questions:
            ranking = lesson_ranking(retriever, item["question"], mode)
            rank = first_rank(ranking, item["expected"])
            ranks.append(rank)
            if item.get("paraphrase"):
                para_ranks.append(rank)
            if verbose and rank != 1:
                print(f"  [{mode}] rank={rank} q={item['question'][:70]!r} got={ranking[:3]}")
        results[mode] = {"all": score(ranks), "paraphrased": score(para_ranks)}
    return results


def print_table(results: dict[str, dict[str, Scores]], questions: list[dict]) -> None:
    paraphrased = sum(1 for q in questions if q.get("paraphrase"))
    print(f"\n{len(questions)} questions ({paraphrased} paraphrased with little keyword overlap)\n")
    print("| Retrieval | hit@1 | hit@5 | MRR | hit@1 (paraphrased) | hit@5 (paraphrased) |")
    print("|---|---|---|---|---|---|")
    for mode, scores in results.items():
        a, p = scores["all"], scores["paraphrased"]
        print(f"| {mode} | {a.hit1:.2f} | {a.hit5:.2f} | {a.mrr:.3f} | {p.hit1:.2f} | {p.hit5:.2f} |")


def main(argv: list[str] | None = None) -> None:
    from app.config import get_settings
    from app.services import build_embedder, build_store

    parser = argparse.ArgumentParser(description="Evaluate vector, keyword and hybrid retrieval.")
    parser.add_argument("--questions", type=Path, default=DEFAULT_QUESTIONS)
    parser.add_argument("--verbose", action="store_true", help="print every question not ranked first")
    args = parser.parse_args(argv)

    settings = get_settings()
    embedder = build_embedder(settings)
    store = build_store(settings, embedder.dim)
    if store.count() == 0:
        sys.exit("The index is empty. Run `python -m app.ingest --content-dir <path>` first.")
    questions = load_questions(args.questions)
    print(f"Index: {store.count()} chunks in {store.kind} store, embeddings {embedder.model_name}")
    results = evaluate(Retriever(store, embedder), questions, args.verbose)
    print_table(results, questions)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
