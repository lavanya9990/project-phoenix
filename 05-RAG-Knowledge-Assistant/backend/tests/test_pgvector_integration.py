"""PgVectorStore against a real Postgres + pgvector.

Uses PGVECTOR_TEST_URL if set, otherwise starts an embedded server with the `pgserver`
package. Skipped automatically when neither is available.
"""

import os

import pytest

from app.ingest import ingest
from app.rag.retriever import Retriever

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def database_url(tmp_path_factory):
    url = os.getenv("PGVECTOR_TEST_URL")
    if url:
        yield url
        return
    pgserver = pytest.importorskip("pgserver", reason="pgserver not installed and PGVECTOR_TEST_URL not set")
    try:
        server = pgserver.get_server(tmp_path_factory.mktemp("pgdata"), cleanup_mode="stop")
    except Exception as exc:  # pragma: no cover - depends on the machine
        pytest.skip(f"pgserver could not start: {exc}")
    yield server.get_uri()
    server.cleanup()


@pytest.fixture
def pg_store(database_url, settings, embedder):
    from app.rag.stores.pgvector import PgVectorStore

    store = PgVectorStore(database_url, dim=embedder.dim)
    ingest(settings.content_dir, embedder, store)
    yield store
    with store.pool.connection() as conn:
        conn.execute("drop table if exists lesson_chunks")
    store.close()


def test_schema_has_hnsw_gin_and_generated_tsvector(pg_store) -> None:
    with pg_store.pool.connection() as conn:
        indexes = dict(conn.execute("select indexname, indexdef from pg_indexes where tablename = 'lesson_chunks'"))
        generated = conn.execute(
            "select is_generated from information_schema.columns "
            "where table_name = 'lesson_chunks' and column_name = 'search_tsv'"
        ).fetchone()[0]
    assert "hnsw" in indexes["lesson_chunks_embedding_hnsw"]
    assert "vector_cosine_ops" in indexes["lesson_chunks_embedding_hnsw"]
    assert "gin" in indexes["lesson_chunks_search_gin"]
    assert generated == "ALWAYS"


def test_pg_vector_keyword_and_hybrid_search(pg_store, embedder) -> None:
    assert pg_store.count() >= 3
    assert pg_store.subjects() == ["dsa", "python", "sql"]

    vector = embedder.embed_query("binary search sorted array")
    top = pg_store.vector_search(vector, k=3)[0]
    assert top.chunk.slug == "dsa/binary-search"
    assert 0 < top.similarity <= 1.0001

    keyword = pg_store.keyword_search("customers LEFT JOIN orders", k=3, vector=vector)
    assert keyword[0].chunk.slug == "sql/joins/left-join"
    assert keyword[0].similarity is not None

    retriever = Retriever(pg_store, embedder)
    assert retriever.search("how do I add an item to a list", k=3)[0].chunk.slug == "python/lists"
    filtered = retriever.search("how do I add an item to a list", k=3, subject="sql")
    assert filtered and {h.chunk.subject for h in filtered} == {"sql"}


def test_pg_reingest_replaces_rows(pg_store, settings, embedder) -> None:
    before = pg_store.count()
    ingest(settings.content_dir, embedder, pg_store)
    assert pg_store.count() == before
