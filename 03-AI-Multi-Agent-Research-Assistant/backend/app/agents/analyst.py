import json

from app.schemas import Analysis, Source
from app.services.llm_service import LLMService

SYSTEM = (
    "Analyze only the supplied sources and separate facts from interpretation. "
    "Return valid JSON."
)
SHAPE = (
    '{"facts": [str], "interpretations": [str], "patterns": [str], '
    '"risks": [str], "opportunities": [str]}'
)


def run(topic: str, sources: list[Source]) -> Analysis:
    payload = json.dumps([source.model_dump() for source in sources])
    prompt = f"Topic: {topic}\nSources: {payload}\nShape: {SHAPE}"
    return LLMService().structured(SYSTEM, prompt, Analysis)
