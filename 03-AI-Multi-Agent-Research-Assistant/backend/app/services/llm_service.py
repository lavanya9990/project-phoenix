import json
from typing import TypeVar

from groq import BadRequestError, Groq
from pydantic import BaseModel, ValidationError

from app.config import get_settings

T = TypeVar("T", bound=BaseModel)

MAX_ANSWER_TOKENS = 3000
ATTEMPTS = 2  # one automatic retry when the answer is not valid JSON


class LLMService:
    def __init__(self) -> None:
        settings = get_settings()
        self.client = Groq(api_key=settings.groq_api_key, timeout=60, max_retries=4)
        self.model = settings.groq_model

    def structured(self, system: str, prompt: str, schema: type[T]) -> T:
        for attempt in range(1, ATTEMPTS + 1):
            try:
                return self._ask(system, prompt, schema)
            except (BadRequestError, json.JSONDecodeError, ValidationError) as exc:
                # Groq answers 400 "json_validate_failed" when the model's JSON is broken or cut off.
                if isinstance(exc, BadRequestError) and "json_validate_failed" not in str(exc):
                    raise
                if attempt == ATTEMPTS:
                    raise RuntimeError(
                        f"Groq returned invalid structured output for {schema.__name__}"
                    ) from exc
        raise AssertionError("unreachable")

    def _ask(self, system: str, prompt: str, schema: type[T]) -> T:
        options = {}
        if self.model.startswith("openai/gpt-oss"):
            # Reasoning model: keep the thinking short so the answer is not cut off.
            options["reasoning_effort"] = "low"
        result = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            response_format={"type": "json_object"},
            temperature=0.2,
            max_completion_tokens=MAX_ANSWER_TOKENS,
            **options,
        )
        content = result.choices[0].message.content
        if not content:
            raise RuntimeError("Groq returned an empty response")
        return schema.model_validate(json.loads(content))
