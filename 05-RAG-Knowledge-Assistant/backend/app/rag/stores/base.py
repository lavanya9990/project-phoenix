import re
from typing import Protocol

import numpy as np

from app.rag.models import Chunk, Hit


class VectorStore(Protocol):
    """Storage for chunks + embeddings with vector search and keyword search.

    Hybrid fusion lives in Retriever, so every store only needs the two primitives.
    """

    kind: str

    def replace_all(self, chunks: list[Chunk], vectors: np.ndarray) -> None:
        """Replace the whole index with these chunks (vectors row-aligned with chunks)."""
        ...

    def count(self) -> int: ...

    def subjects(self) -> list[str]: ...

    def vector_search(self, vector: np.ndarray, k: int, subject: str | None = None) -> list[Hit]:
        """Top-k chunks by cosine similarity, optionally only from one subject."""
        ...

    def keyword_search(
        self, query: str, k: int, subject: str | None = None, vector: np.ndarray | None = None
    ) -> list[Hit]:
        """Top-k chunks by full-text relevance. If vector is given, also report cosine similarity."""
        ...


# Only pure filler words. Words like "where", "if", "in", "and", "or", "as", "is", "while"
# stay searchable because they are keywords in SQL, Python and other languages.
STOPWORDS = frozenset(
    """a an the i me my you your we our it its this that these those of to for from with on at by
    be been are was were do does did can could should would will so than there their them they""".split()
)
TOKEN = re.compile(r"[a-z0-9_]+(?:\+\+|#)?")


def tokenize(text: str, stem=None) -> list[str]:
    """Lowercase word tokens without stopwords (keeps c++ and c#), optionally stemmed."""
    words = [w for w in TOKEN.findall(text.lower()) if w not in STOPWORDS]
    return [stem(w) for w in words] if stem else words
