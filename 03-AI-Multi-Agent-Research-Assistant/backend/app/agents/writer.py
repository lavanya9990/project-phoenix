from app.schemas import Analysis, FactCheck, FinalReport
from app.services.llm_service import LLMService

SYSTEM = (
    "Write from supported claims, qualify uncertainty, omit unsupported claims, "
    "and return valid JSON."
)
SHAPE = (
    '{"title": str, "executive_summary": str, "key_findings": [str], '
    '"detailed_analysis": str, "risks_and_limitations": [str], "conclusion": str}'
)


def run(topic: str, analysis: Analysis, checked: FactCheck) -> FinalReport:
    prompt = (
        f"Topic: {topic}\n"
        f"Analysis: {analysis.model_dump_json()}\n"
        f"Fact check: {checked.model_dump_json()}\n"
        f"Shape: {SHAPE}"
    )
    return LLMService().structured(SYSTEM, prompt, FinalReport)
