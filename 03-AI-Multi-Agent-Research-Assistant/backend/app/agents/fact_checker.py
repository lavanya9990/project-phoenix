import json

from app.schemas import Analysis, FactCheck, Source
from app.services.llm_service import LLMService

SYSTEM = (
    "Check claims strictly against the supplied sources. Never invent URLs. "
    "Return valid JSON."
)
SHAPE = (
    '{"claims": [{"claim": str, "status": "supported|uncertain|unsupported", '
    '"explanation": str, "source_urls": [str]}]}'
)


def run(analysis: Analysis, sources: list[Source]) -> FactCheck:
    payload = json.dumps([source.model_dump() for source in sources])
    prompt = f"Analysis: {analysis.model_dump_json()}\nSources: {payload}\nShape: {SHAPE}"
    result = LLMService().structured(SYSTEM, prompt, FactCheck)

    # Drop any citation the model made up: only captured source URLs are allowed.
    known_urls = {source.url for source in sources}
    for claim in result.claims:
        claim.source_urls = [url for url in claim.source_urls if url in known_urls]
    return result
