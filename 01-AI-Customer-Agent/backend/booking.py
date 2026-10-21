"""Appointment-booking intent detection and the step-by-step booking flow."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable

START_BOOKING_PHRASES = (
    "i want to book",
    "book an appointment",
    "book appointment",
    "book now",
    "appointment booking",
    "schedule an appointment",
    "reserve appointment",
    "book meeting",
    "schedule meeting",
    "i need an appointment",
    "i want appointment",
)

APPOINTMENT_FAQ_PHRASES = (
    "do you offer appointments",
    "appointments available",
    "do you have appointments",
    "can i get an appointment",
    "are appointments available",
)

CONFIRMATION_WORDS = {
    "yes", "yeah", "yep", "ok", "okay", "sure", "book", "book now",
    "appointment", "start", "continue",
}

REJECTION_WORDS = {"no", "nope", "not now", "later", "cancel"}

CANCEL_WORDS = {"cancel", "stop", "exit"}

FAQ_HINT_WORDS = (
    "where", "location", "hour", "hours", "open", "contact", "support",
    "phone", "email", "business", "appointment",
)

NOT_A_NAME = {
    "yes", "no", "ok", "okay", "sure", "book", "appointment", "hi", "hello",
}


@dataclass
class BookingState:
    """Booking progress for a single chat session."""

    active: bool = False
    offered: bool = False
    step: str | None = None
    lead: dict[str, str] = field(default_factory=dict)

    def reset(self) -> None:
        self.active = False
        self.offered = False
        self.step = None
        self.lead = {}


def _normalize(text: str) -> str:
    return text.lower().strip()


def is_start_booking_intent(text: str) -> bool:
    message = _normalize(text)
    return any(phrase in message for phrase in START_BOOKING_PHRASES)


def is_appointment_faq(text: str) -> bool:
    message = _normalize(text)
    return any(phrase in message for phrase in APPOINTMENT_FAQ_PHRASES)


def is_booking_confirmation(text: str) -> bool:
    return _normalize(text) in CONFIRMATION_WORDS


def is_booking_rejection(text: str) -> bool:
    return _normalize(text) in REJECTION_WORDS


def looks_like_faq(text: str) -> bool:
    message = _normalize(text)
    return "?" in message or any(word in message for word in FAQ_HINT_WORDS)


def is_valid_name(name: str) -> bool:
    cleaned = name.strip()
    if cleaned.lower() in NOT_A_NAME or looks_like_faq(cleaned):
        return False
    if len(cleaned) < 2 or len(cleaned.split()) > 4:
        return False
    return bool(re.search(r"[A-Za-z]", cleaned))


def normalize_phone(phone: str) -> str:
    return re.sub(r"\D", "", phone)


def is_valid_phone(phone: str) -> bool:
    return 10 <= len(normalize_phone(phone)) <= 15


def handle_booking_step(
    state: BookingState,
    text: str,
    save_lead: Callable[[dict[str, str]], None],
) -> str:
    """Advance the booking flow by one message and return the reply."""
    message = text.strip()

    if _normalize(message) in CANCEL_WORDS:
        state.reset()
        return "Appointment booking cancelled. How else can I help you?"

    if not state.active:
        state.reset()
        state.active = True
        state.step = "name"
        return "Sure, I can help you book an appointment. Please share your name."

    if state.step == "name":
        if not is_valid_name(message):
            return (
                "You are currently booking an appointment. "
                "Please share your name, or type cancel."
            )
        state.lead["name"] = message
        state.step = "phone"
        return f"Thanks {message}. Please share your phone number."

    if state.step == "phone":
        if not is_valid_phone(message):
            return "Please enter a valid phone number with 10 to 15 digits."
        state.lead["phone"] = normalize_phone(message)
        state.step = "preferred_time"
        return "Great. What is your preferred appointment time?"

    if state.step == "preferred_time":
        if looks_like_faq(message) or len(message) < 3:
            return (
                "Please share your preferred appointment time, like "
                "'tomorrow evening' or 'Monday 2 PM'. You can type cancel to stop booking."
            )

        lead = {
            **state.lead,
            "preferred_time": message,
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "status": "new",
        }
        save_lead(lead)
        state.reset()
        return (
            f"Thank you, {lead['name']}. Your appointment request has been recorded. "
            "Our team will contact you soon."
        )

    state.reset()
    return "Something went wrong while booking the appointment. Please try again."
