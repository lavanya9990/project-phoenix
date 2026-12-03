"""Reciprocal Rank Fusion (Cormack et al., 2009)."""

from app.rag.models import Hit

RRF_K = 60


def reciprocal_rank_fusion(result_lists: list[list[Hit]], k: int = RRF_K, limit: int | None = None) -> list[Hit]:
    """Merge ranked lists: score(chunk) = sum over lists of 1 / (k + rank).

    Rank starts at 1. A chunk found by both vector and keyword search rises to the top
    even if neither ranked it first. The best known cosine similarity is kept.
    """
    fused: dict[str, Hit] = {}
    for hits in result_lists:
        for rank, hit in enumerate(hits, start=1):
            entry = fused.get(hit.chunk.id)
            if entry is None:
                entry = fused[hit.chunk.id] = Hit(chunk=hit.chunk, score=0.0, similarity=hit.similarity)
            entry.score += 1.0 / (k + rank)
            if hit.similarity is not None and (entry.similarity is None or hit.similarity > entry.similarity):
                entry.similarity = hit.similarity
    ranked = sorted(fused.values(), key=lambda h: (-h.score, h.chunk.id))
    return ranked[:limit] if limit else ranked
