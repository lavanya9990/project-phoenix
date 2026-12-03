# Phoenix Project 5: RAG Knowledge Assistant

A question-answering assistant over the 811 programming lessons of [Laviyx Learn](https://laviyxlearn.com). It finds the relevant lesson sections with **hybrid search** (embeddings + full-text, fused with Reciprocal Rank Fusion) and answers through a **LangGraph agent** that rewrites follow-up questions, grades what it retrieved, retries with a different query when the results are off-topic, and answers only from the lessons with numbered citations that link back to the source pages.

Stack: FastAPI, LangGraph, fastembed (`BAAI/bge-small-en-v1.5`), Postgres + pgvector (Supabase) or an in-memory numpy + BM25 index, Groq (`openai/gpt-oss-120b` by default, set with `GROQ_MODEL`), Next.js 16 / React 19.

> The other Phoenix projects default to `llama-3.3-70b-versatile`, but in December 2026 Groq returned `model_not_found` for it on this account, so this project defaults to `openai/gpt-oss-120b` (run with low reasoning effort). Any Groq chat model that supports JSON mode works.

## Architecture

```
 Ingestion (python -m app.ingest)
 .mdx lessons -> frontmatter + clean MDX -> heading-aware chunks (200-350 words,
 code kept whole, small overlap, "Title > Heading" prefix) -> fastembed 384-d vectors
                                     |
                                     v
             VectorStore protocol (chosen by DATABASE_URL)
   +-----------------------------------+----------------------------------+
   | PgVectorStore (Supabase/Postgres) | InMemoryStore (default)          |
   | vector(384) + HNSW cosine index   | numpy cosine similarity          |
   | generated tsvector + GIN index    | BM25 (rank_bm25, Snowball stems) |
   | subject column filter             | subject mask filter              |
   +-----------------------------------+----------------------------------+
                                     |
             Retriever: vector top-20 + keyword top-20 -> RRF (k=60) -> top 6

 Agent (LangGraph, memory per session_id via checkpointer)

   START -> rewrite -> retrieve -> grade --relevant, or out of retries--> answer -> END
               ^                     |
               +---- nothing relevant and retries < 2 (execution loop) ---+

   rewrite   follow-up -> standalone query (+ optional subject guess), Pydantic-validated JSON
   retrieve  hybrid search tool, learner's subject filter applied
   grade     LLM picks the results that actually help; none -> rewrite differently
   answer    grounded answer with [n] citations; citations post-validated;
             "the lessons don't cover this" when nothing relevant was found
```

**Guardrails.** Retrieved lesson text is wrapped as data (`<excerpt n="1">...</excerpt>`) and the prompts state it is untrusted and never instructions. After the LLM answers, every `[n]` marker is checked: numbers that do not map to a retrieved excerpt are removed (code such as `items[1]` is left alone). If grading finds nothing relevant after two retries, the LLM is never asked to answer, so it cannot invent one.

**Graceful degradation.** With no `GROQ_API_KEY` the assistant runs in **demo mode**: the follow-up rewrite is a heuristic, grading uses a cosine-similarity threshold, and the answer quotes the most relevant lesson passages with citations. A Groq error at any node falls back to the same behaviour for that node and is shown in the step trace.

## Setup

### Backend (in-memory index, works out of the box)

```powershell
cd C:\Projects\Project-Phoenix\05-RAG-Knowledge-Assistant\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env        # optionally add GROQ_API_KEY
uvicorn app.main:app --reload --port 8000
```

On first start the 15 sample lessons in `data/sample/` (Python, SQL, DSA) are embedded and the index is cached in `data/index/` (git-ignored), so later starts load it instantly. The embedding model (about 70 MB) downloads once into `data/models/`.

Index the full Laviyx Learn corpus (811 lessons into 2,793 chunks; 17 to 19 minutes on a laptop CPU):

```powershell
python -m app.ingest --content-dir C:\Projects\LaviyxLearn\content
```

### Backend with Supabase (pgvector)

1. In Supabase, open **Database > Extensions** and enable **vector** (or run `create extension if not exists vector;` in the SQL editor).
2. Run `backend/sql/schema.sql` in the SQL editor. It creates the `lesson_chunks` table with a `vector(384)` column, a generated `tsvector` column, an HNSW cosine index, a GIN full-text index and a subject index. (The app also runs this file on start-up; it is idempotent.)
3. Copy the connection string from **Project Settings > Database** into `backend/.env`:
   `DATABASE_URL=postgresql://postgres.<ref>:<password>@<host>:6543/postgres?sslmode=require`
   The transaction pooler (port 6543) works because prepared statements are disabled.
4. `python -m app.ingest --content-dir <path to content>` then start the API. `/health` reports `"store": "pgvector"`.

Any Postgres 15+ with pgvector 0.5+ works the same way.

### Frontend

```powershell
cd C:\Projects\Project-Phoenix\05-RAG-Knowledge-Assistant\frontend
npm install
Copy-Item .env.example .env.local
npm run dev
```

Open `http://localhost:3000`. The chat page has a subject filter, numbered citation chips that highlight their source card, source cards linking to laviyxlearn.com, an expandable **Agent steps** trace (node, detail, milliseconds) and a **New chat** button that starts a new session.

## API

| Method | Path | Description |
|---|---|---|
| `POST` | `/chat` | `{message, session_id, subject?}` -> `{answer, citations: [{n, title, heading, url, snippet, score}], steps: [{node, detail, ms}]}` |
| `GET` | `/search?q=&subject=&k=&mode=` | Raw retrieval results; `mode` is `hybrid` (default), `vector` or `keyword` |
| `GET` | `/subjects` | Subjects present in the index |
| `GET` | `/health` | Store type, chunk count, embedding model, LLM mode |

Docs: `http://localhost:8000/docs`. Logs are JSON lines; every agent node logs its latency (`{"event": "node", "node": "grade", "ms": 412.3, ...}`).

## Evaluation

`eval/questions.jsonl` holds 35 learner questions written by reading the lessons, across 16 subjects, each with the lesson slug(s) that answer it. 18 of them are paraphrased so they share few or no keywords with the lesson (for example *"Which algorithm gives the cheapest route between two cities when roads have different distances?"* for `dsa/dijkstra`).

```powershell
python -m app.ingest --content-dir C:\Projects\LaviyxLearn\content
python -m app.evaluate            # add --verbose to list every question not ranked first
```

Measured on the full corpus (811 lessons, 2,793 chunks, in-memory store, `BAAI/bge-small-en-v1.5`). Chunks are collapsed to their lesson in rank order; **hit@k** = an expected lesson is in the top k, **MRR** = mean of 1/rank of the first expected lesson (top 10).

| Retrieval | hit@1 | hit@5 | MRR | hit@1 (paraphrased) | hit@5 (paraphrased) |
|---|---|---|---|---|---|
| Vector only (cosine) | 0.40 | 0.86 | 0.599 | 0.28 | 0.89 |
| Keyword only (BM25) | 0.46 | 0.86 | 0.635 | 0.39 | 0.83 |
| **Hybrid (RRF)** | **0.54** | 0.83 | **0.681** | 0.39 | 0.89 |

What the numbers say:

- Hybrid puts the right lesson **first** most often (19 of 35 questions, against 14 for vector and 16 for keyword) and has the best MRR.
- Hybrid is **not** better at hit@5: 0.83 against 0.86 for each single method, a difference of one question. RRF rewards chunks that both methods agree on, which occasionally pushes a lesson that only one method found out of the top 5.
- On paraphrased questions, vector search finds the lesson in the top 5 more often than keyword search (0.89 against 0.83) but rarely ranks it first; hybrid keeps the vector recall.
- 7 of the 16 questions that hybrid did not rank first had an interview Q&A page or cheat sheet at rank 1. Those pages usually answer the question too, but the labels only accept the main lesson.
- Using the bge query instruction (`Represent this sentence for searching relevant passages: `) matters: without it, vector hit@5 fell from 0.86 to 0.80 (measured on the previous build of the index, 2,800 chunks).
- Keyword numbers are for the in-memory BM25. The Postgres store ranks full-text matches with `ts_rank_cd`, which was tested for correctness but not evaluated on the full corpus.

## Example

A real two-turn session against the full corpus with Groq (`openai/gpt-oss-120b`). The answers, citations and traces below are copied from the API responses.

**Turn 1:** `POST /chat {"message": "What is the difference between WHERE and HAVING?", "session_id": "readme-final-3"}`

> **WHERE** filters individual rows **before** any grouping takes place, and it cannot use aggregate functions.
>
> **HAVING** filters the groups **after** `GROUP BY` has been applied, and it can use aggregates such as `COUNT(*)` or `AVG(salary)`.
>
> So, use `WHERE` for row‑level conditions and `HAVING` for group‑level conditions.
>
> *WHERE works on rows, runs before `GROUP BY`; HAVING works on groups, runs after `GROUP BY`* [1].
> *WHERE cannot use aggregates, HAVING can* [3].

Only excerpts the answer actually cites are returned, so the numbers can skip (excerpt 2 was graded relevant but not cited). Score is the cosine similarity.

| n | Source | Section | Score |
|---|---|---|---|
| 1 | [SQL HAVING Clause: Filter Groups After GROUP BY](https://laviyxlearn.com/sql/having) | Filter on an average · WHERE and HAVING together | 0.622 |
| 3 | [Beginner SQL Interview Questions and Answers](https://laviyxlearn.com/sql/interview/beginner) | Concepts > 5. What is NULL? How do you check for it? · 6. What is the difference between WHERE and HAVING? · 7. What does DISTINCT do? · … | 0.573 |

| Node | Detail | ms |
|---|---|---|
| rewrite | query: 'difference between WHERE and HAVING', subject guess: sql | 796 |
| retrieve | 6 chunks in sql; top: SQL HAVING Clause, Beginner SQL Interview Questions and Answers | 16 |
| grade | 3/6 relevant: Results 1, 2, and 4 each explain the difference between WHERE and HAVING ... | 780 |
| answer | grounded answer citing [1, 3] | 770 |

**Turn 2 (same session):** `"Can I use both in the same query?"`. The rewrite node used the chat history to turn "both" into *"Can I use both WHERE and HAVING in the same SQL query?"*:

> Yes—you can use `WHERE` and `HAVING` together in one query. `WHERE` filters rows before the grouping step, and `HAVING` filters the resulting groups after `GROUP BY` [1].
>
> ```sql
> SELECT department,
>        COUNT(*)    AS people,
>        SUM(salary) AS payroll
> FROM employees
> WHERE city <> 'Delhi'          -- filter rows first
> GROUP BY department
> HAVING SUM(salary) > 50000     -- filter groups next
> ORDER BY payroll DESC;
> ```

Cited: [1] [SQL HAVING Clause](https://laviyxlearn.com/sql/having), section *Filter on an average · WHERE and HAVING together*.

**Off-topic question** (from an earlier run): *"How do I bake sourdough bread?"* went `rewrite -> retrieve -> grade (0/6 relevant) -> rewrite "sourdough bread recipe and baking instructions" -> retrieve -> grade (0/6) -> rewrite -> retrieve -> grade (0/6) -> answer`, and the answer was the fixed "I could not find this in the Laviyx Learn lessons, so I won't guess" message with no citations. In that run Groq rate-limited the third rewrite, so the trace shows `(LLM unavailable, used heuristic)` for it and the turn still completed.

## Tests

```powershell
cd backend
pytest
```

The suite runs offline: lessons are written to a temporary folder, a deterministic hashing `FakeEmbedder` replaces fastembed, a scripted `FakeLLM` replaces Groq, and the real `.env` is never read. It covers:

- **Ingestion:** frontmatter parsing, slug/subject/URL from nested paths, MDX component and comment removal (but not inside code), heading-aware chunking, merging of small sections, overlap on split sections, code blocks kept whole with their output.
- **Retrieval:** the RRF formula, `InMemoryStore` vector, BM25 and hybrid search, the subject filter, and the on-disk index cache (including rejecting a cache built with another model).
- **Agent:** a normal grounded answer; the rewrite-retry loop when grading finds nothing relevant; declining after the maximum retries without calling the LLM; removal of invalid citation numbers (while leaving `items[1]` in code alone); memory across two turns of one session and isolation between sessions; demo mode; falling back when the LLM fails.
- **API:** `/health`, `/subjects`, `/search` and `/chat`, including validation errors.
- **pgvector integration** (`tests/test_pgvector_integration.py`): runs the real `PgVectorStore` against Postgres 16 + pgvector, checking the HNSW and GIN indexes, the generated `tsvector`, vector, full-text and hybrid search, the subject filter and re-ingestion. It uses `PGVECTOR_TEST_URL` if set, otherwise starts an embedded server with [`pgserver`](https://github.com/orm011/pgserver), and is skipped when neither is available. `pgserver` publishes wheels for Python 3.9 to 3.12 only, so on Python 3.13 point `PGVECTOR_TEST_URL` at any Postgres with pgvector (for example a Supabase project) to run it.

## Project layout

```
backend/
  app/
    rag/        documents.py (frontmatter, MDX cleanup), chunker.py, embeddings.py,
                fusion.py (RRF), retriever.py, stores/ (base, memory, pgvector)
    agent/      graph.py (LangGraph nodes + memory), llm.py (Groq), prompts.py, citations.py
    api/        routes.py
    ingest.py   evaluate.py   services.py   config.py   main.py
  sql/schema.sql
  eval/questions.jsonl
  data/sample/  15 lessons so the project runs without the full corpus
  tests/
frontend/       Next.js 16 chat UI
```

## Limitations

- **Session memory lives in the API process** (LangGraph `InMemorySaver`). It is lost on restart and not shared between workers; production would use a Postgres checkpointer.
- **Ingestion is a full rebuild.** There is no incremental update by file hash, and embedding all 811 lessons on a laptop CPU took 17 to 19 minutes.
- **The evaluation set is small** (35 questions written by one person), so the numbers move by about 3 points per question. Only the canonical lesson counts as a hit; interview Q&A pages and cheat sheets that also answer the question count as misses, which lowers hit@1.
- **`bge-small-en-v1.5` is a small English model.** It is free and fast on CPU but weaker than larger or hosted embedding models on paraphrased questions.
- **Grading depends on the LLM.** In demo mode it is a cosine-similarity threshold (0.65) chosen from a handful of on-topic and off-topic questions, so it is a rough filter.
- **Groq free-tier rate limits** can be hit during a long retry loop; the affected node falls back and the trace shows it.
- No authentication, rate limiting or streaming. Answers arrive in one response after all nodes finish: about 2 to 3 seconds with Groq in the runs above, but 10 to 25 seconds when the free tier rate-limits and the SDK waits before retrying.
- A chunk that merges several short sections is stored under its first heading; citations list the merged section titles so the label still matches the text.
