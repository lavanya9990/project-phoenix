import pytest
from pydantic import ValidationError

from app.schemas import AIAnalysis, LeadCreate
from app.services.ai_service import demo_analysis


def test_health(client) -> None:
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert body["ai_mode"] == "demo"


def test_invalid_lead_is_rejected(client) -> None:
    assert client.post("/api/leads", json={}).status_code == 422


def test_crud_and_stats(client, payload) -> None:
    created = client.post("/api/leads", json=payload)
    assert created.status_code == 201
    lead = created.json()
    assert lead["lead_status"] in ["Hot", "Warm", "Cold"]
    assert lead["workflow_status"] == "skipped"
    assert lead["error_message"] is None

    assert len(client.get("/api/leads").json()) == 1
    assert len(client.get("/api/leads", params={"q": "bright"}).json()) == 1
    assert client.get("/api/leads", params={"q": "nobody"}).json() == []

    updated = client.patch(f"/api/leads/{lead['id']}", json={"follow_up_status": "completed"})
    assert updated.json()["follow_up_status"] == "completed"

    stats = client.get("/api/dashboard/stats").json()
    assert stats["total_leads"] == 1
    assert stats["pending_follow_ups"] == 0

    assert client.delete(f"/api/leads/{lead['id']}").status_code == 204
    assert client.get(f"/api/leads/{lead['id']}").status_code == 404


def test_invalid_status_filter_is_rejected(client) -> None:
    assert client.get("/api/leads", params={"lead_status": "Lukewarm"}).status_code == 422


def test_ai_output_is_validated() -> None:
    with pytest.raises(ValidationError):
        AIAnalysis(
            summary="x",
            detected_service="x",
            business_need="x",
            urgency="x",
            budget_category="x",
            lead_score=101,
            lead_status="Maybe",
            recommended_action="x",
            personalized_reply="x",
        )


def test_demo_scoring_is_explainable(payload) -> None:
    detailed = demo_analysis(LeadCreate(**payload))
    vague = demo_analysis(
        LeadCreate(full_name="Sam Lee", email="sam@example.com", enquiry="Tell me more please")
    )

    assert detailed.lead_score == 95 and detailed.lead_status == "Hot"
    assert vague.lead_score == 35 and vague.lead_status == "Cold"


def test_n8n_success(monkeypatch, client, payload) -> None:
    async def success(data, settings):
        return "completed", {"success": True}

    monkeypatch.setattr("app.services.lead_service.trigger_workflow", success)
    result = client.post("/api/leads", json=payload).json()
    assert result["workflow_status"] == "completed"


def test_n8n_failure_keeps_the_lead(monkeypatch, client, payload) -> None:
    async def failure(data, settings):
        raise RuntimeError("Workflow failed (ConnectError)")

    monkeypatch.setattr("app.services.lead_service.trigger_workflow", failure)
    result = client.post("/api/leads", json=payload).json()
    assert result["workflow_status"] == "failed"
    assert result["ai_summary"]
    assert "Workflow failed" in result["error_message"]


def test_ai_failure_falls_back_to_rule_based_scoring(monkeypatch, client, payload) -> None:
    async def broken(lead, settings):
        raise RuntimeError("AI analysis failed (HTTPStatusError)")

    sent: list[dict] = []

    async def capture(data, settings):
        sent.append(data)
        return "completed", {}

    monkeypatch.setattr("app.services.lead_service.analyze_lead", broken)
    monkeypatch.setattr("app.services.lead_service.trigger_workflow", capture)
    result = client.post("/api/leads", json=payload).json()

    assert result["lead_status"] == "Hot"
    assert result["workflow_status"] == "completed"
    assert "rule-based scoring" in result["error_message"]
    assert sent[0]["lead_score"] == result["lead_score"]
