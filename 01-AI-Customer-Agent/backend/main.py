"""FastAPI entrypoint for the Phoenix AI customer support agent."""

from __future__ import annotations

import logging
import os
import uuid
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

from assistant import SessionStore, get_reply, load_llm_config  # noqa: E402
from business_config import get_public_business_config  # noqa: E402
from lead_store import LeadStore  # noqa: E402

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

app = FastAPI(title="Phoenix AI Customer Support Agent", version="1.1.0")

frontend_url = os.getenv("FRONTEND_URL", "http://localhost:3000").strip()
app.add_middleware(
    CORSMiddleware,
    allow_origins=sorted({
        frontend_url,
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    }),
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

llm_config = load_llm_config()
sessions = SessionStore()
lead_store = LeadStore(BASE_DIR / os.getenv("LEADS_FILE", "leads.json"))


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    session_id: str | None = Field(default=None, max_length=64)


class ChatResponse(BaseModel):
    reply: str
    session_id: str


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "mode": llm_config.provider}


@app.get("/business-config")
def business_config() -> dict:
    return get_public_business_config()


@app.get("/leads")
def list_leads() -> dict:
    leads = lead_store.all()
    return {"count": len(leads), "leads": leads}


@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> ChatResponse:
    session_id = request.session_id or uuid.uuid4().hex
    session = sessions.get(session_id)
    reply = get_reply(llm_config, session, request.message.strip(), lead_store.add)
    return ChatResponse(reply=reply, session_id=session_id)
