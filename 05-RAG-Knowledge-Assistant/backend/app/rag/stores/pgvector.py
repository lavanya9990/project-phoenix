"""Postgres + pgvector store: HNSW cosine search and full-text search (tsvector + GIN)."""

from pathlib import Path

import numpy as np
import psycopg
from pgvector.psycopg import register_vector
from psycopg_pool import ConnectionPool

from app.rag.models import Chunk, Hit

SCHEMA_FILE = Path(__file__).resolve().parents[3] / "sql" / "schema.sql"
SCHEMA_DIM = 384
COLUMNS = "id, subject, slug, url, title, heading, chunk_index, content"

VECTOR_SQL = f"""
    select {COLUMNS}, 1 - (embedding <=> %(vector)s) as similarity
    from lesson_chunks
    where %(subject)s::text is null or subject = %(subject)s
    order by embedding <=> %(vector)s
    limit %(k)s
"""

# plainto_tsquery joins words with AND, which is too strict for questions; switch to OR
# and let ts_rank_cd reward chunks that match more (and rarer) words.
KEYWORD_SQL = f"""
    with q as (
        select nullif(replace(plainto_tsquery('english', %(query)s)::text, '&', '|'), '')::tsquery as query
    )
    select {COLUMNS}, ts_rank_cd(search_tsv, q.query) as rank{{similarity}}
    from lesson_chunks, q
    where q.query is not null
      and search_tsv @@ q.query
      and (%(subject)s::text is null or subject = %(subject)s)
    order by rank desc, id
    limit %(k)s
"""

INSERT_SQL = f"""
    insert into lesson_chunks ({COLUMNS}, embedding)
    values (%s, %s, %s, %s, %s, %s, %s, %s, %s)
"""


def _chunk(row) -> Chunk:
    return Chunk(*row[:8])


class PgVectorStore:
    kind = "pgvector"

    def __init__(self, database_url: str, dim: int = SCHEMA_DIM, min_size: int = 1, max_size: int = 5) -> None:
        if dim != SCHEMA_DIM:
            raise ValueError(f"sql/schema.sql uses vector({SCHEMA_DIM}); the embedder returns {dim} dimensions")
        self.dim = dim
        self.ensure_schema(database_url)
        # prepare_threshold=None keeps psycopg compatible with transaction poolers (Supabase port 6543).
        self.pool = ConnectionPool(
            database_url,
            min_size=min_size,
            max_size=max_size,
            kwargs={"autocommit": True, "prepare_threshold": None},
            configure=register_vector,
            open=True,
        )

    @staticmethod
    def ensure_schema(database_url: str) -> None:
        with psycopg.connect(database_url, autocommit=True, prepare_threshold=None) as conn:
            conn.execute(SCHEMA_FILE.read_text(encoding="utf-8"))

    def close(self) -> None:
        self.pool.close()

    def replace_all(self, chunks: list[Chunk], vectors: np.ndarray) -> None:
        vectors = np.asarray(vectors, dtype=np.float32)
        if len(chunks) != len(vectors):
            raise ValueError("chunks and vectors must have the same length")
        rows = [
            (c.id, c.subject, c.slug, c.url, c.title, c.heading, c.chunk_index, c.content, vectors[i])
            for i, c in enumerate(chunks)
        ]
        with self.pool.connection() as conn, conn.transaction():
            with conn.cursor() as cur:
                cur.execute("truncate lesson_chunks")
                cur.executemany(INSERT_SQL, rows)

    def count(self) -> int:
        with self.pool.connection() as conn:
            return conn.execute("select count(*) from lesson_chunks").fetchone()[0]

    def subjects(self) -> list[str]:
        with self.pool.connection() as conn:
            return [r[0] for r in conn.execute("select distinct subject from lesson_chunks order by 1")]

    def vector_search(self, vector: np.ndarray, k: int, subject: str | None = None) -> list[Hit]:
        params = {"vector": np.asarray(vector, dtype=np.float32), "subject": subject, "k": k}
        with self.pool.connection() as conn:
            conn.execute("set hnsw.ef_search = 100")  # more candidates, so filtered queries still fill k
            rows = conn.execute(VECTOR_SQL, params).fetchall()
        return [Hit(_chunk(r), score=float(r[8]), similarity=float(r[8])) for r in rows]

    def keyword_search(
        self, query: str, k: int, subject: str | None = None, vector: np.ndarray | None = None
    ) -> list[Hit]:
        params = {"query": query, "subject": subject, "k": k}
        similarity = ""
        if vector is not None:
            similarity = ", 1 - (embedding <=> %(vector)s) as similarity"
            params["vector"] = np.asarray(vector, dtype=np.float32)
        with self.pool.connection() as conn:
            rows = conn.execute(KEYWORD_SQL.format(similarity=similarity), params).fetchall()
        return [
            Hit(_chunk(r), score=float(r[8]), similarity=float(r[9]) if vector is not None else None)
            for r in rows
        ]
