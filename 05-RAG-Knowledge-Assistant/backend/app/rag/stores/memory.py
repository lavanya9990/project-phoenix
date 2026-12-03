"""In-memory vector store: numpy cosine search + BM25 keyword search, cached to disk."""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from rank_bm25 import BM25Okapi

from app.rag.models import Chunk, Hit
from app.rag.stores.base import tokenize

logger = logging.getLogger(__name__)

CHUNKS_FILE = "chunks.json"
VECTORS_FILE = "vectors.npy"
META_FILE = "meta.json"


def _stemmer():
    """Snowball stemmer (same family Postgres uses), if available."""
    try:
        from py_rust_stemmers import SnowballStemmer

        return SnowballStemmer("english").stem_word
    except ImportError:  # pragma: no cover - fastembed installs it
        return None


class InMemoryStore:
    kind = "memory"

    def __init__(self, dim: int = 384, index_dir: Path | None = None) -> None:
        self.dim = dim
        self.index_dir = Path(index_dir) if index_dir else None
        self.stem = _stemmer()
        self.chunks: list[Chunk] = []
        self.vectors = np.zeros((0, dim), dtype=np.float32)
        self.chunk_subjects = np.array([], dtype=object)
        self.bm25: BM25Okapi | None = None

    # --- building -----------------------------------------------------------------
    def replace_all(self, chunks: list[Chunk], vectors: np.ndarray) -> None:
        vectors = np.asarray(vectors, dtype=np.float32)
        if len(chunks) != len(vectors):
            raise ValueError("chunks and vectors must have the same length")
        self.chunks = list(chunks)
        self.vectors = vectors.reshape(len(chunks), self.dim) if chunks else np.zeros((0, self.dim), np.float32)
        self.chunk_subjects = np.array([c.subject for c in self.chunks], dtype=object)
        corpus = [tokenize(c.text, self.stem) for c in self.chunks]
        self.bm25 = BM25Okapi(corpus) if corpus else None

    def save(self, embedding_model: str) -> None:
        """Write the index to index_dir so the next start does not re-embed."""
        if not self.index_dir:
            return
        self.index_dir.mkdir(parents=True, exist_ok=True)
        (self.index_dir / CHUNKS_FILE).write_text(
            json.dumps([c.to_dict() for c in self.chunks], ensure_ascii=False), encoding="utf-8"
        )
        np.save(self.index_dir / VECTORS_FILE, self.vectors)
        meta = {
            "embedding_model": embedding_model,
            "dim": self.dim,
            "chunks": len(self.chunks),
            "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        (self.index_dir / META_FILE).write_text(json.dumps(meta, indent=2), encoding="utf-8")

    def load(self, embedding_model: str) -> bool:
        """Load a cached index built with the same embedding model. Returns False if unusable."""
        if not self.index_dir or not (self.index_dir / META_FILE).exists():
            return False
        try:
            meta = json.loads((self.index_dir / META_FILE).read_text(encoding="utf-8"))
            if meta.get("embedding_model") != embedding_model or meta.get("dim") != self.dim:
                logger.info("Cached index was built with another model; it will be rebuilt")
                return False
            rows = json.loads((self.index_dir / CHUNKS_FILE).read_text(encoding="utf-8"))
            vectors = np.load(self.index_dir / VECTORS_FILE)
        except (OSError, ValueError) as exc:
            logger.warning("Could not read cached index: %s", exc)
            return False
        self.replace_all([Chunk(**row) for row in rows], vectors)
        return True

    # --- reading ------------------------------------------------------------------
    def count(self) -> int:
        return len(self.chunks)

    def subjects(self) -> list[str]:
        return sorted(set(self.chunk_subjects.tolist()))

    def _mask(self, subject: str | None) -> np.ndarray:
        if subject is None:
            return np.ones(len(self.chunks), dtype=bool)
        return self.chunk_subjects == subject

    @staticmethod
    def _top(scores: np.ndarray, mask: np.ndarray, k: int) -> list[int]:
        candidates = np.flatnonzero(mask)
        if not len(candidates) or k <= 0:
            return []
        order = np.argsort(-scores[candidates], kind="stable")[:k]
        return candidates[order].tolist()

    def vector_search(self, vector: np.ndarray, k: int, subject: str | None = None) -> list[Hit]:
        if not self.chunks:
            return []
        sims = self.vectors @ np.asarray(vector, dtype=np.float32)
        return [
            Hit(self.chunks[i], score=float(sims[i]), similarity=float(sims[i]))
            for i in self._top(sims, self._mask(subject), k)
        ]

    def keyword_search(
        self, query: str, k: int, subject: str | None = None, vector: np.ndarray | None = None
    ) -> list[Hit]:
        tokens = tokenize(query, self.stem)
        if not self.chunks or not tokens or self.bm25 is None:
            return []
        scores = np.asarray(self.bm25.get_scores(tokens))
        mask = self._mask(subject) & (scores > 0)
        sims = self.vectors @ np.asarray(vector, dtype=np.float32) if vector is not None else None
        return [
            Hit(self.chunks[i], score=float(scores[i]), similarity=float(sims[i]) if sims is not None else None)
            for i in self._top(scores, mask, k)
        ]
