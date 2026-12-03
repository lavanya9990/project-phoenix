-- Schema for the pgvector store (Postgres 15+ with pgvector 0.5+, e.g. Supabase).
-- Safe to run more than once.

create extension if not exists vector;

create table if not exists lesson_chunks (
    id          text primary key,              -- "<slug>#<chunk_index>"
    subject     text not null,                 -- e.g. "python"
    slug        text not null,                 -- e.g. "python/lists"
    url         text not null,                 -- public lesson URL
    title       text not null,
    heading     text not null,
    chunk_index integer not null,
    content     text not null,
    embedding   vector(384) not null,          -- BAAI/bge-small-en-v1.5
    -- Full-text column kept in sync by Postgres. Title and heading weigh more than body text.
    search_tsv  tsvector generated always as (
        setweight(to_tsvector('english', coalesce(title, '')), 'A') ||
        setweight(to_tsvector('english', coalesce(heading, '')), 'B') ||
        setweight(to_tsvector('english', content), 'C')
    ) stored
);

-- Approximate nearest-neighbour index for cosine distance (<=>).
create index if not exists lesson_chunks_embedding_hnsw
    on lesson_chunks using hnsw (embedding vector_cosine_ops);

-- Full-text index for keyword search.
create index if not exists lesson_chunks_search_gin
    on lesson_chunks using gin (search_tsv);

-- Structured metadata filter.
create index if not exists lesson_chunks_subject_idx
    on lesson_chunks (subject);
