import json
import logging

from sqlalchemy.orm import Session

from app.config import Settings
from app.models import Lead
from app.schemas import AIAnalysis, LeadCreate
from app.services.ai_service import analyze_lead, demo_analysis
from app.services.n8n_service import trigger_workflow

logger = logging.getLogger(__name__)


def _apply_analysis(lead: Lead, analysis: AIAnalysis) -> None:
    for field, value in analysis.model_dump().items():
        setattr(lead, "ai_summary" if field == "summary" else field, value)


def _workflow_payload(lead: Lead) -> dict:
    return {
        "lead_id": lead.id,
        "full_name": lead.full_name,
        "email": lead.email,
        "phone": lead.phone,
        "company_name": lead.company_name,
        "lead_status": lead.lead_status,
        "lead_score": lead.lead_score,
        "summary": lead.ai_summary,
        "recommended_action": lead.recommended_action,
        "personalized_reply": lead.personalized_reply,
    }


async def create_qualified_lead(db: Session, data: LeadCreate, settings: Settings) -> Lead:
    # Persist first so an AI or n8n outage can never lose the enquiry.
    lead = Lead(**data.model_dump())
    db.add(lead)
    db.commit()
    db.refresh(lead)

    errors: list[str] = []

    try:
        analysis = await analyze_lead(data, settings)
    except RuntimeError as exc:
        logger.warning("Lead %s: %s; using rule-based scoring", lead.id, exc)
        errors.append(f"{exc}; rule-based scoring was used instead.")
        analysis = demo_analysis(data)
    _apply_analysis(lead, analysis)
    db.commit()

    try:
        lead.workflow_status, result = await trigger_workflow(_workflow_payload(lead), settings)
        lead.workflow_result = json.dumps(result)
    except RuntimeError as exc:
        logger.warning("Lead %s: %s", lead.id, exc)
        lead.workflow_status = "failed"
        errors.append(str(exc))

    lead.error_message = " ".join(errors) or None
    db.commit()
    db.refresh(lead)
    return lead
