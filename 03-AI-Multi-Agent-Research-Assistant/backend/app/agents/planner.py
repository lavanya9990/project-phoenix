from app.schemas import ResearchPlan
from app.services.llm_service import LLMService

QUESTION_COUNT = {"quick": 3, "standard": 5, "deep": 8}

SYSTEM = "You are a research planner. Return only valid JSON."
SHAPE = '{"title": str, "questions": [{"question": str, "rationale": str}]}'


def run(topic: str, depth: str) -> ResearchPlan:
    count = QUESTION_COUNT[depth]
    prompt = (
        f"Create a focused plan for '{topic}' with exactly {count} questions.\n"
        f"Shape: {SHAPE}"
    )
    plan = LLMService().structured(SYSTEM, prompt, ResearchPlan)
    if not plan.questions:
        raise RuntimeError("Planner returned no research questions")
    # Models occasionally return extra questions; keep the requested depth.
    plan.questions = plan.questions[:count]
    return plan
