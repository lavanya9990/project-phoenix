"""Wires settings into the embedder, store, retriever and agent."""

import logging
from dataclasses import dataclass

from app.agent.graph import Assistant
from app.agent.llm import GroqLLM, LLM
from app.config import Settings
from app.rag.embeddings import Embedder, FastEmbedder
from app.rag.retriever import Retriever
from app.rag.stores.base import VectorStore
from app.rag.stores.memory import InMemoryStore

logger = logging.getLogger(__name__)


@dataclass
class Services:
    settings: Settings
    embedder: Embedder
    store: VectorStore
    retriever: Retriever
    assistant: Assistant


def build_embedder(settings: Settings) -> Embedder:
    return FastEmbedder(settings.embedding_model, cache_dir=settings.model_cache_dir)


def build_store(settings: Settings, dim: int, load_cache: bool = True) -> VectorStore:
    """PgVectorStore when DATABASE_URL is set, otherwise the disk-cached InMemoryStore."""
    if settings.database_url:
        from app.rag.stores.pgvector import PgVectorStore

        return PgVectorStore(settings.database_url, dim=dim)
    store = InMemoryStore(dim=dim, index_dir=settings.index_dir)
    if load_cache:
        store.load(settings.embedding_model)
    return store


def build_llm(settings: Settings) -> LLM | None:
    return GroqLLM(settings.groq_api_key, settings.groq_model) if settings.groq_api_key else None


def build_services(
    settings: Settings,
    embedder: Embedder | None = None,
    store: VectorStore | None = None,
    llm: LLM | None = None,
) -> Services:
    """Create everything the API needs. An empty index is built from CONTENT_DIR on first start."""
    from app.ingest import ingest

    embedder = embedder or build_embedder(settings)
    store = store or build_store(settings, embedder.dim)
    if store.count() == 0:
        logger.info("index is empty; ingesting", extra={"event": "startup", "content_dir": str(settings.content_dir)})
        ingest(settings.content_dir, embedder, store, settings.site_url)
    retriever = Retriever(store, embedder)
    assistant = Assistant(
        retriever,
        llm if llm is not None else build_llm(settings),
        subjects=store.subjects(),
        top_k=settings.top_k,
        max_retries=settings.max_retries,
        relevance_threshold=settings.relevance_threshold,
    )
    return Services(settings, embedder, store, retriever, assistant)
