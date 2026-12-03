"""Text embedders. Every embedder returns L2-normalised float32 vectors."""

import hashlib
import re
from pathlib import Path
from typing import Protocol

import numpy as np

# bge models retrieve better when short queries carry this instruction (documents do not).
BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


class Embedder(Protocol):
    model_name: str
    dim: int

    def embed_documents(self, texts: list[str]) -> np.ndarray: ...

    def embed_query(self, text: str) -> np.ndarray: ...


def normalize(vectors: np.ndarray) -> np.ndarray:
    vectors = np.asarray(vectors, dtype=np.float32)
    norms = np.linalg.norm(vectors, axis=-1, keepdims=True)
    return vectors / np.where(norms == 0, 1, norms)


class FastEmbedder:
    """Local CPU embeddings with fastembed (ONNX). Free, no API key.

    The model (about 70 MB for bge-small) is downloaded once into cache_dir.
    """

    def __init__(self, model_name: str = "BAAI/bge-small-en-v1.5", cache_dir: Path | None = None) -> None:
        from fastembed import TextEmbedding  # imported lazily so tests never load ONNX

        self.model_name = model_name
        self._model = TextEmbedding(model_name=model_name, cache_dir=str(cache_dir) if cache_dir else None)
        self.dim = len(next(iter(self._model.embed(["dimension probe"]))))
        self.query_prefix = BGE_QUERY_PREFIX if "bge" in model_name.lower() else ""

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        return normalize(np.array(list(self._model.embed(texts, batch_size=64))))

    def embed_query(self, text: str) -> np.ndarray:
        return normalize(np.array(next(iter(self._model.embed([self.query_prefix + text])))))


TOKEN = re.compile(r"[a-z0-9_]+")


class FakeEmbedder:
    """Deterministic bag-of-words hashing embedder for tests: no model, no network.

    Texts that share words get similar vectors, which is enough to test ranking logic.
    """

    def __init__(self, dim: int = 384) -> None:
        self.model_name = "fake-hashing-embedder"
        self.dim = dim

    def _vector(self, text: str) -> np.ndarray:
        vector = np.zeros(self.dim, dtype=np.float32)
        for token in TOKEN.findall(text.lower()):
            digest = hashlib.md5(token.encode()).digest()
            index = int.from_bytes(digest[:4], "little") % self.dim
            vector[index] += 1.0 if digest[4] % 2 else -1.0
        return vector

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        return normalize(np.stack([self._vector(t) for t in texts]))

    def embed_query(self, text: str) -> np.ndarray:
        return normalize(self._vector(text))
