import json
import logging

from sqlalchemy.orm import Session

from app.config import get_settings
from app.graph.workflow import workflow
from app.models import Research
from app.schemas import FinalReport, ResearchRequest, ResearchResponse

logger = logging.getLogger(__name__)


def _bullets(items: list[str]) -> str:
    return "\n".join(f"- {item}" for item in items)


def markdown(report: FinalReport, sources: list[dict]) -> str:
    # The source list comes from captured search results, never from the LLM.
    links = _bullets([f"[{source['title']}]({source['url']})" for source in sources])
    return "\n\n".join(
        [
            f"# {report.title}",
            "## Executive Summary",
            report.executive_summary,
            "## Key Findings",
            _bullets(report.key_findings),
            "## Detailed Analysis",
            report.detailed_analysis,
            "## Risks and Limitations",
            _bullets(report.risks_and_limitations),
            "## Conclusion",
            report.conclusion,
            "## Sources",
            links,
        ]
    )


def to_response(row: Research) -> ResearchResponse:
    return ResearchResponse(
        research_id=row.id,
        topic=row.topic,
        status=row.status,
        research_depth=row.research_depth,
        plan=json.loads(row.plan_json),
        sources=json.loads(row.sources_json),
        final_report=row.final_report,
        error_message=row.error_message,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def execute(db: Session, request: ResearchRequest) -> ResearchResponse:
    row = Research(
        topic=request.topic,
        research_depth=request.research_depth,
        status="running",
    )
    db.add(row)
    db.commit()
    db.refresh(row)

    try:
        get_settings().validate_api_keys()
        state = workflow.invoke(
            {
                "topic": request.topic,
                "research_depth": request.research_depth,
                "errors": [],
                "current_step": "starting",
            }
        )
        report = FinalReport.model_validate(state["final_report"])
        row.plan_json = json.dumps(state["plan"])
        row.sources_json = json.dumps(state["sources"])
        row.final_report = markdown(report, state["sources"])
        row.status = "completed"
    except Exception as exc:  # Any failure is persisted so the user sees why.
        logger.exception("Research %s failed", row.id)
        row.status = "failed"
        row.error_message = str(exc) or type(exc).__name__

    db.commit()
    db.refresh(row)
    return to_response(row)
