"""LLM client interface. The agent only needs structured JSON output and plain text."""

import json
from typing import Protocol, TypeVar

from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)


class LLM(Protocol):
    model: str

    def structured(self, system: str, prompt: str, schema: type[T]) -> T:
        """Return the model's JSON answer validated against schema (raises on invalid output)."""
        ...

    def complete(self, system: str, prompt: str) -> str: ...


class GroqLLM:
    def __init__(self, api_key: str, model: str, timeout: float = 30.0) -> None:
        from groq import Groq

        self.client = Groq(api_key=api_key, timeout=timeout, max_retries=1)
        self.model = model

    def _chat(self, system: str, prompt: str, **options) -> str:
        if self.model.startswith("openai/gpt-oss"):
            # Reasoning models: keep thinking short so answers stay fast and within max_tokens.
            options["reasoning_effort"] = "low"
        result = self.client.chat.completions.create(
            model=self.model,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            **options,
        )
        content = result.choices[0].message.content
        if not content:
            raise RuntimeError("Groq returned an empty response")
        return content

    def structured(self, system: str, prompt: str, schema: type[T]) -> T:
        content = self._chat(system, prompt, response_format={"type": "json_object"}, temperature=0)
        try:
            return schema.model_validate(json.loads(content))
        except (json.JSONDecodeError, ValidationError) as exc:
            raise RuntimeError(f"Groq returned invalid structured output for {schema.__name__}") from exc

    def complete(self, system: str, prompt: str) -> str:
        return self._chat(system, prompt, temperature=0.2, max_tokens=1500)
