import importlib
import json

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def api(tmp_path, monkeypatch):
    # Force offline demo mode and an isolated leads file for every test.
    for key in ("GROQ_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.setenv(key, "")
    monkeypatch.setenv("LEADS_FILE", str(tmp_path / "leads.json"))

    import main

    main = importlib.reload(main)
    return main, TestClient(main.app), tmp_path / "leads.json"


def chat(client: TestClient, message: str, session_id: str | None = None) -> dict:
    response = client.post("/chat", json={"message": message, "session_id": session_id})
    assert response.status_code == 200
    return response.json()


def test_health_reports_demo_mode(api) -> None:
    _, client, _ = api
    assert client.get("/health").json() == {"status": "ok", "mode": "demo"}


def test_faq_in_demo_mode(api) -> None:
    _, client, _ = api
    assert "working hours" in chat(client, "What are your business hours?")["reply"]


def test_booking_is_saved_and_listed(api) -> None:
    _, client, leads_file = api
    session = chat(client, "Book appointment")["session_id"]
    chat(client, "Asha Rao", session)
    chat(client, "9876543210", session)
    final = chat(client, "Tomorrow evening", session)

    assert "recorded" in final["reply"]
    assert json.loads(leads_file.read_text())[0]["name"] == "Asha Rao"
    assert client.get("/leads").json()["count"] == 1


def test_sessions_do_not_share_booking_state(api) -> None:
    _, client, _ = api
    first = chat(client, "Book appointment")["session_id"]
    second = chat(client, "What are your business hours?")

    assert second["session_id"] != first
    assert "working hours" in second["reply"]
    assert "phone number" in chat(client, "Asha Rao", first)["reply"]


def test_empty_message_is_rejected(api) -> None:
    _, client, _ = api
    assert client.post("/chat", json={"message": ""}).status_code == 422
