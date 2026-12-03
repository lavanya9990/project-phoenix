"""Hybrid retrieval: vector search + keyword search fused with Reciprocal Rank Fusion."""

from typing import Literal

from app.rag.embeddings import Embedder
from app.rag.fusion import reciprocal_rank_fusion
from app.rag.models import Hit
from app.rag.stores.base import VectorStore

Mode = Literal["hybrid", "vector", "keyword"]


class Retriever:
    def __init__(self, store: VectorStore, embedder: Embedder, candidates: int = 20) -> None:
        self.store = store
        self.embedder = embedder
        self.candidates = candidates  # how many results each method contributes before fusion

    def search(self, query: str, k: int = 6, subject: str | None = None, mode: Mode = "hybrid") -> list[Hit]:
        query = query.strip()
        if not query:
            return []
        vector = self.embedder.embed_query(query)
        if mode == "vector":
            return self.store.vector_search(vector, k, subject)
        if mode == "keyword":
            return self.store.keyword_search(query, k, subject, vector)
        depth = max(self.candidates, k)
        vector_hits = self.store.vector_search(vector, depth, subject)
        keyword_hits = self.store.keyword_search(query, depth, subject, vector)
        return reciprocal_rank_fusion([vector_hits, keyword_hits], limit=k)
