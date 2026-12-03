"""Build the search index from Laviyx Learn lessons.

    python -m app.ingest                                   # sample lessons (CONTENT_DIR)
    python -m app.ingest --content-dir C:\\path\\to\\content  # full corpus

Writes to Postgres when DATABASE_URL is set, otherwise to the on-disk in-memory index.
"""

import argparse
import logging
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from app.rag.chunker import chunk_lessons
from app.rag.documents import load_lessons
from app.rag.embeddings import Embedder
from app.rag.stores.base import VectorStore

logger = logging.getLogger(__name__)


@dataclass
class IngestStats:
    lessons: int
    chunks: int
    subjects: int
    seconds: float


def ingest(
    content_dir: Path,
    embedder: Embedder,
    store: VectorStore,
    site_url: str = "https://laviyxlearn.com",
) -> IngestStats:
    """Parse, chunk, embed and store every lesson. Replaces the previous index."""
    started = time.perf_counter()
    lessons = load_lessons(Path(content_dir), site_url)
    chunks = chunk_lessons(lessons)
    vectors = embedder.embed_documents([c.text for c in chunks])
    store.replace_all(chunks, vectors)
    save = getattr(store, "save", None)
    if save:
        save(embedder.model_name)
    stats = IngestStats(
        lessons=len(lessons),
        chunks=len(chunks),
        subjects=len({lesson.subject for lesson in lessons}),
        seconds=round(time.perf_counter() - started, 1),
    )
    logger.info(
        "ingest finished",
        extra={"event": "ingest", "lessons": stats.lessons, "chunks": stats.chunks, "seconds": stats.seconds},
    )
    return stats


def main(argv: list[str] | None = None) -> None:
    from app.config import get_settings
    from app.logging_setup import configure_logging
    from app.services import build_embedder, build_store

    parser = argparse.ArgumentParser(description="Index Laviyx Learn lessons for retrieval.")
    parser.add_argument("--content-dir", type=Path, help="Folder with .mdx lessons (default: CONTENT_DIR)")
    args = parser.parse_args(argv)

    configure_logging()
    settings = get_settings()
    content_dir = args.content_dir or settings.content_dir
    embedder = build_embedder(settings)
    store = build_store(settings, embedder.dim, load_cache=False)
    stats = ingest(content_dir, embedder, store, settings.site_url)
    print(
        f"Indexed {stats.lessons} lessons from {content_dir} into {stats.chunks} chunks "
        f"({stats.subjects} subjects, {store.kind} store, {embedder.model_name}) in {stats.seconds}s"
    )


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
