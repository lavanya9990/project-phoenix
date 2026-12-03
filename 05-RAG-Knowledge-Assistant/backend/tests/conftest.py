import os

# Never read the developer's real .env and never reach Groq or a real database from tests.
os.environ["RAG_IGNORE_ENV_FILE"] = "1"
for name in ("GROQ_API_KEY", "DATABASE_URL", "CONTENT_DIR", "INDEX_DIR"):
    os.environ.pop(name, None)

import re  # noqa: E402
from pathlib import Path  # noqa: E402

import pytest  # noqa: E402

from app.agent.graph import Assistant, GradeResult, RewriteResult  # noqa: E402
from app.config import Settings  # noqa: E402
from app.ingest import ingest  # noqa: E402
from app.rag.embeddings import FakeEmbedder  # noqa: E402
from app.rag.retriever import Retriever  # noqa: E402
from app.rag.stores.memory import InMemoryStore  # noqa: E402

LESSONS = {
    "python/lists.mdx": """---
title: "Python Lists: Create, Add and Remove Items"
description: "Lists in Python."
keywords: ["python list"]
---

A **list** stores items in order. Lists are mutable, so you can change them after creating them.

## Adding items

Use `append()` to add one item to the end of a list:

```python
fruits = ["apple"]
fruits.append("banana")
print(fruits)
```

```output
['apple', 'banana']
```

## Removing items

Use `remove()` to delete an item by value and `pop()` to delete by index.

<Mistake title="Removing while looping">
Changing a list while looping over it skips items.
</Mistake>
""",
    "sql/joins/left-join.mdx": """---
title: "SQL LEFT JOIN Explained"
description: "Keep every row from the left table."
---

## LEFT JOIN syntax

A LEFT JOIN keeps every customer, even customers with no orders. Missing order columns become NULL.

```sql
SELECT c.name, o.total
FROM customers c
LEFT JOIN orders o ON o.customer_id = c.id;
```
""",
    "dsa/binary-search.mdx": """---
title: "Binary Search Explained"
description: "Search a sorted array in logarithmic time."
---

## How binary search works

Binary search halves a sorted array at each step, so it runs in O(log n) time.
Compare the middle element with the target and discard the half that cannot contain it.
""",
}


@pytest.fixture
def lessons_dir(tmp_path: Path) -> Path:
    root = tmp_path / "content"
    for relative, text in LESSONS.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


@pytest.fixture
def settings(tmp_path: Path, lessons_dir: Path) -> Settings:
    return Settings(
        _env_file=None,
        groq_api_key="",
        database_url="",
        content_dir=lessons_dir,
        index_dir=tmp_path / "index",
        relevance_threshold=0.05,
    )


@pytest.fixture
def embedder() -> FakeEmbedder:
    return FakeEmbedder()


@pytest.fixture
def store(settings: Settings, embedder: FakeEmbedder) -> InMemoryStore:
    store = InMemoryStore(dim=embedder.dim, index_dir=settings.index_dir)
    ingest(settings.content_dir, embedder, store)
    return store


@pytest.fixture
def retriever(store, embedder) -> Retriever:
    return Retriever(store, embedder)


class FakeLLM:
    """Scripted stand-in for Groq. Queued replies are used first, then sensible defaults:
    rewrite echoes the latest message, grade marks results 1-2 relevant, answer cites [1]."""

    model = "fake-llm"

    def __init__(self, rewrites=None, grades=None, answers=None, fail=False) -> None:
        self.rewrites = list(rewrites or [])
        self.grades = list(grades or [])
        self.answers = list(answers or [])
        self.fail = fail
        self.calls: list[tuple[str, str, str]] = []  # (kind, system, prompt)

    def structured(self, system, prompt, schema):
        self.calls.append((schema.__name__, system, prompt))
        if self.fail:
            raise RuntimeError("provider down")
        if schema is RewriteResult:
            if self.rewrites:
                return RewriteResult.model_validate(self.rewrites.pop(0))
            latest = re.search(r"Latest message: (.+)", prompt).group(1)
            return RewriteResult(query=latest)
        if schema is GradeResult:
            return GradeResult.model_validate(self.grades.pop(0) if self.grades else {"relevant": [1, 2]})
        raise AssertionError(f"unexpected schema {schema}")

    def complete(self, system, prompt):
        self.calls.append(("answer", system, prompt))
        if self.fail:
            raise RuntimeError("provider down")
        return self.answers.pop(0) if self.answers else "Use append() to add an item [1]."

    def kinds(self) -> list[str]:
        return [kind for kind, _, _ in self.calls]


@pytest.fixture
def fake_llm() -> FakeLLM:
    return FakeLLM()


@pytest.fixture
def make_assistant(retriever, store):
    def make(llm=None, **options) -> Assistant:
        options.setdefault("relevance_threshold", 0.05)
        return Assistant(retriever, llm, subjects=store.subjects(), **options)

    return make
