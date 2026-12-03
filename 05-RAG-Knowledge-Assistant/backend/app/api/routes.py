import logging
import time
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request

from app.agent.graph import snippet
from app.rag.chunker import section_label
from app.schemas import ChatRequest, ChatResponse, Health, SearchResult
from app.services import Services

logger = logging.getLogger(__name__)
router = APIRouter()


def services(request: Request) -> Services:
    return request.app.state.services


def check_subject(svc: Services, subject: str | None) -> None:
    if subject and subject not in svc.assistant.subjects:
        raise HTTPException(status_code=422, detail=f"Unknown subject '{subject}'")


@router.get("/health", response_model=Health)
def health(request: Request) -> Health:
    svc = services(request)
    llm = svc.assistant.llm
    return Health(
        status="healthy",
        store=svc.store.kind,
        chunks=svc.store.count(),
        subjects=len(svc.assistant.subjects),
        embedding_model=svc.embedder.model_name,
        llm_mode=svc.assistant.mode,
        llm_model=llm.model if llm else None,
    )


@router.get("/subjects", response_model=list[str])
def subjects(request: Request) -> list[str]:
    return services(request).assistant.subjects


@router.get("/search", response_model=list[SearchResult])
def search(
    request: Request,
    q: str = Query(min_length=1, max_length=500),
    subject: str | None = Query(default=None, max_length=50),
    k: int = Query(default=5, ge=1, le=20),
    mode: Literal["hybrid", "vector", "keyword"] = "hybrid",
) -> list[SearchResult]:
    svc = services(request)
    subject = subject or None
    check_subject(svc, subject)
    hits = svc.retriever.search(q, k=k, subject=subject, mode=mode)
    return [
        SearchResult(
            n=i,
            title=h.chunk.title,
            heading=section_label(h.chunk.heading, h.chunk.content),
            url=h.chunk.url,
            subject=h.chunk.subject,
            slug=h.chunk.slug,
            snippet=snippet(h.chunk.content),
            score=round(h.score, 6),
            similarity=round(h.similarity, 4) if h.similarity is not None else None,
        )
        for i, h in enumerate(hits, 1)
    ]


@router.post("/chat", response_model=ChatResponse)
def chat(payload: ChatRequest, request: Request) -> dict:
    svc = services(request)
    check_subject(svc, payload.subject)
    started = time.perf_counter()
    result = svc.assistant.chat(payload.message, payload.session_id, payload.subject)
    logger.info(
        "chat answered",
        extra={
            "event": "chat",
            "session_id": payload.session_id,
            "ms": round((time.perf_counter() - started) * 1000, 1),
            "citations": len(result["citations"]),
            "nodes": [s["node"] for s in result["steps"]],
        },
    )
    return result
