"""Chat routing: booking flow first, then the LLM, then a local demo fallback."""

from __future__ import annotations

import logging
import os
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

from openai import OpenAI

from booking import (
    BookingState,
    handle_booking_step,
    is_appointment_faq,
    is_booking_confirmation,
    is_booking_rejection,
    is_start_booking_intent,
)
from business_config import (
    FAQ,
    SERVICES,
    WELCOME_MESSAGE,
    build_business_info,
    format_contact_details,
)

logger = logging.getLogger(__name__)

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
HISTORY_LIMIT = 8
SESSION_TTL_SECONDS = 30 * 60
MAX_SESSIONS = 1000


@dataclass
class LLMConfig:
    provider: str  # "groq", "openai" or "demo"
    model: str
    client: OpenAI | None


def load_llm_config() -> LLMConfig:
    """Prefer Groq (used across Project Phoenix), then OpenAI, else demo mode."""
    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    if groq_key:
        return LLMConfig(
            provider="groq",
            model=os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile").strip(),
            client=OpenAI(api_key=groq_key, base_url=GROQ_BASE_URL),
        )

    openai_key = os.getenv("OPENAI_API_KEY", "").strip()
    if openai_key:
        return LLMConfig(
            provider="openai",
            model=os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip(),
            client=OpenAI(api_key=openai_key),
        )

    return LLMConfig(provider="demo", model="", client=None)


SYSTEM_PROMPT = f"""You are a friendly AI customer support assistant for a business.

Use only the business information below to answer customer questions.

{build_business_info()}

Rules:
- Keep replies short and helpful.
- If the user wants to book an appointment, tell them to type "Book appointment".
- If you do not know the answer, say you will connect them to a human support team.
- Do not make up business details.
- Never give medical diagnoses; suggest booking a consultation instead.
"""


@dataclass
class ChatSession:
    booking: BookingState = field(default_factory=BookingState)
    history: list[dict[str, str]] = field(default_factory=list)
    last_seen: float = field(default_factory=time.monotonic)

    def remember(self, role: str, content: str) -> None:
        self.history.append({"role": role, "content": content})
        del self.history[:-HISTORY_LIMIT]


class SessionStore:
    """In-memory chat sessions, so each visitor has their own booking flow."""

    def __init__(self) -> None:
        self._sessions: dict[str, ChatSession] = {}
        self._lock = threading.Lock()

    def get(self, session_id: str) -> ChatSession:
        now = time.monotonic()
        with self._lock:
            self._evict(now)
            session = self._sessions.setdefault(session_id, ChatSession())
            session.last_seen = now
            return session

    def _evict(self, now: float) -> None:
        expired = [
            key for key, session in self._sessions.items()
            if now - session.last_seen > SESSION_TTL_SECONDS
        ]
        for key in expired:
            del self._sessions[key]
        while len(self._sessions) >= MAX_SESSIONS:
            oldest = min(self._sessions, key=lambda k: self._sessions[k].last_seen)
            del self._sessions[oldest]


def demo_reply(text: str) -> str:
    message = text.lower()

    if "emergency" in message:
        return f"Demo mode: {FAQ['emergency']}"
    if "insurance" in message:
        return f"Demo mode: {FAQ['insurance']}"
    if "hour" in message or "open" in message or "timing" in message:
        return f"Demo mode: {FAQ['timings']}"
    if "location" in message or "where" in message or "address" in message:
        return f"Demo mode: {FAQ['location']}"
    if any(word in message for word in ("contact", "support", "phone", "email")):
        return f"Demo mode: You can contact us by {format_contact_details()}."
    if any(word in message for word in ("service", "speciality", "specialty", "doctor")):
        return f"Demo mode: Our services include {', '.join(SERVICES)}."

    return f"Demo mode: {WELCOME_MESSAGE}"


def llm_reply(config: LLMConfig, session: ChatSession, text: str) -> str:
    if config.client is None:
        return demo_reply(text)

    try:
        response = config.client.chat.completions.create(
            model=config.model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                *session.history,
                {"role": "user", "content": text},
            ],
            temperature=0.3,
            max_tokens=300,
        )
        content = response.choices[0].message.content
        return content.strip() if content else demo_reply(text)
    except Exception as error:  # Provider errors must never break the chat.
        logger.warning("LLM request failed (%s); using demo reply", type(error).__name__)
        return demo_reply(text)


def get_reply(
    config: LLMConfig,
    session: ChatSession,
    text: str,
    save_lead: Callable[[dict[str, str]], None],
) -> str:
    booking = session.booking

    if booking.active:
        return handle_booking_step(booking, text, save_lead)
    if booking.offered and is_booking_confirmation(text):
        booking.offered = False
        return handle_booking_step(booking, text, save_lead)
    if booking.offered and is_booking_rejection(text):
        booking.reset()
        return "No problem. I can also help with business hours, location, and contact details."
    if is_appointment_faq(text):
        booking.offered = True
        return f"{FAQ['appointment']} Would you like to book one now? Reply Yes or Book."
    if is_start_booking_intent(text):
        return handle_booking_step(booking, text, save_lead)

    # Only general questions go into LLM history, so names and phone
    # numbers from the booking flow are never sent to the provider.
    booking.offered = False
    reply = llm_reply(config, session, text)
    session.remember("user", text)
    session.remember("assistant", reply)
    return reply
