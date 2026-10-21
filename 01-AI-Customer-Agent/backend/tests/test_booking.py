from booking import (
    BookingState,
    handle_booking_step,
    is_valid_name,
    is_valid_phone,
    normalize_phone,
)


def run(messages: list[str]) -> tuple[list[str], list[dict]]:
    state = BookingState()
    saved: list[dict] = []
    replies = [handle_booking_step(state, m, saved.append) for m in messages]
    return replies, saved


def test_full_booking_saves_one_lead() -> None:
    replies, saved = run(["book appointment", "Asha Rao", "+91 98765-43210", "Monday 2 PM"])

    assert "Thank you, Asha Rao" in replies[-1]
    assert saved == [
        {
            "name": "Asha Rao",
            "phone": "919876543210",
            "preferred_time": "Monday 2 PM",
            "created_at": saved[0]["created_at"],
            "status": "new",
        }
    ]


def test_invalid_answers_are_reprompted() -> None:
    replies, saved = run(["book appointment", "yes", "Asha", "123", "where are you?"])

    assert "share your name" in replies[1]
    assert "valid phone number" in replies[3]
    assert "Please enter" in replies[3]
    assert saved == []


def test_cancel_resets_flow() -> None:
    state = BookingState()
    handle_booking_step(state, "book appointment", lambda lead: None)
    reply = handle_booking_step(state, "cancel", lambda lead: None)

    assert "cancelled" in reply
    assert state.active is False and state.lead == {}


def test_validators() -> None:
    assert is_valid_name("Ravi Kumar")
    assert not is_valid_name("hello")
    assert not is_valid_name("what are your hours?")
    assert normalize_phone("(987) 654-3210") == "9876543210"
    assert is_valid_phone("9876543210")
    assert not is_valid_phone("12345")
