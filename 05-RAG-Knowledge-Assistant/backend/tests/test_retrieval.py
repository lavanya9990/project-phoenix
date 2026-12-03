import numpy as np
import pytest

from app.rag.fusion import reciprocal_rank_fusion
from app.rag.models import Chunk, Hit
from app.rag.stores.memory import InMemoryStore


def chunk(id_: str, subject: str = "python") -> Chunk:
    return Chunk(id=id_, subject=subject, slug=id_, url="u", title="t", heading="h", chunk_index=0, content="c")


def test_rrf_scores_follow_the_formula() -> None:
    a, b, c = chunk("a"), chunk("b"), chunk("c")
    fused = reciprocal_rank_fusion([[Hit(a, 0.9), Hit(b, 0.8)], [Hit(b, 5.0), Hit(c, 4.0)]], k=60)
    scores = {h.chunk.id: h.score for h in fused}
    assert scores["b"] == pytest.approx(1 / 62 + 1 / 61)
    assert scores["a"] == pytest.approx(1 / 61)
    assert scores["c"] == pytest.approx(1 / 62)
    assert [h.chunk.id for h in fused] == ["b", "a", "c"]  # found by both lists -> first


def test_rrf_keeps_best_similarity_and_limit() -> None:
    a, b = chunk("a"), chunk("b")
    fused = reciprocal_rank_fusion(
        [[Hit(a, 1.0, similarity=0.4)], [Hit(a, 3.0, similarity=0.7), Hit(b, 2.0)]], limit=1
    )
    assert len(fused) == 1
    assert fused[0].chunk.id == "a" and fused[0].similarity == 0.7


def test_rrf_handles_empty_lists() -> None:
    assert reciprocal_rank_fusion([[], []]) == []


def test_vector_search_finds_the_matching_lesson(retriever) -> None:
    hits = retriever.search("binary search sorted array", k=3, mode="vector")
    assert hits[0].chunk.slug == "dsa/binary-search"
    assert hits[0].similarity == pytest.approx(hits[0].score)


def test_keyword_search_uses_bm25_and_reports_similarity(retriever) -> None:
    hits = retriever.search("LEFT JOIN customers", k=3, mode="keyword")
    assert hits[0].chunk.slug == "sql/joins/left-join"
    assert hits[0].similarity is not None


def test_keyword_search_with_only_stopwords_returns_nothing(store) -> None:
    assert store.keyword_search("the of to", k=5) == []


def test_hybrid_search_and_subject_filter(retriever) -> None:
    hits = retriever.search("how do I add an item to a list", k=4)
    assert hits[0].chunk.slug == "python/lists"
    filtered = retriever.search("how do I add an item to a list", k=4, subject="sql")
    assert filtered and {h.chunk.subject for h in filtered} == {"sql"}
    assert retriever.search("lists", subject="no-such-subject") == []
    assert retriever.search("   ") == []


def test_index_is_cached_to_disk_and_reloaded(store, settings, embedder) -> None:
    assert (settings.index_dir / "vectors.npy").exists()
    reloaded = InMemoryStore(dim=embedder.dim, index_dir=settings.index_dir)
    assert reloaded.load(embedder.model_name)
    assert reloaded.count() == store.count()
    assert reloaded.subjects() == ["dsa", "python", "sql"]
    np.testing.assert_allclose(reloaded.vectors, store.vectors)


def test_cache_built_with_another_model_is_ignored(store, settings, embedder) -> None:
    assert not InMemoryStore(dim=embedder.dim, index_dir=settings.index_dir).load("some-other-model")
    assert not InMemoryStore(dim=embedder.dim, index_dir=settings.index_dir / "missing").load(embedder.model_name)


def test_replace_all_rejects_mismatched_vectors() -> None:
    with pytest.raises(ValueError):
        InMemoryStore(dim=4).replace_all([chunk("a")], np.zeros((2, 4)))
