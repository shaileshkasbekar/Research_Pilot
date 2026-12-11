"""Groq LLM access through LangChain, with validated structured (JSON) output.

Why our own `structured()` helper instead of free-form text?
Agents exchange data, not prose. Every response is parsed into a Pydantic model;
if the model returns invalid JSON or a wrong shape, we send the validation error
back and ask for a correction (one repair attempt). Downstream code never sees
unvalidated model output.
"""
import json
import logging
import re
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from app.config import get_settings

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

REASONING_MODELS = ("gpt-oss", "qwen3")
REASONING_TOKEN_HEADROOM = 1000


class LLMError(Exception):
    pass


def _extract_json(text: str) -> str:
    text = text.strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if fenced:
        return fenced.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        return text[start : end + 1]
    return text


class LLMService:
    def __init__(self) -> None:
        self.settings = get_settings()
        if not self.settings.groq_api_key:
            raise LLMError("GROQ_API_KEY is not configured. Add it to backend/.env")
        self._cache: dict[tuple[bool, int], object] = {}

    def _chat(self, fast: bool, max_tokens: int):
        key = (fast, max_tokens)
        if key not in self._cache:
            from langchain_groq import ChatGroq

            model = self.settings.groq_fast_model if fast else self.settings.groq_model
            extra = {}
            if any(tag in model for tag in REASONING_MODELS):
                # Reasoning models "think" before answering, and those tokens count toward
                # max_tokens, so reserve extra room for them.
                extra["reasoning_effort"] = self.settings.llm_reasoning_effort
                max_tokens += REASONING_TOKEN_HEADROOM
            self._cache[key] = ChatGroq(
                model=model,
                api_key=self.settings.groq_api_key,
                temperature=self.settings.llm_temperature,
                max_retries=self.settings.llm_max_retries,  # retries 429/5xx with backoff
                max_tokens=max_tokens,
                **extra,
            ).bind(response_format={"type": "json_object"})
        return self._cache[key]

    def structured(self, system: str, user: str, schema: type[T], *, fast: bool = False, max_tokens: int = 2048) -> T:
        from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

        schema_json = json.dumps(schema.model_json_schema(), separators=(",", ":"))
        messages = [
            SystemMessage(
                content=f"{system}\n\nRespond ONLY with a single JSON object that conforms to this JSON schema:\n{schema_json}"
            ),
            HumanMessage(content=user),
        ]
        last_error: Exception | None = None
        for attempt in range(2):
            try:
                response = self._chat(fast, max_tokens).invoke(messages)
            except Exception as exc:  # noqa: BLE001 - Groq raises various error types
                # Groq returns 400 json_validate_failed when the model emits invalid JSON.
                if "json_validate_failed" in str(exc) and attempt == 0:
                    last_error = exc
                    messages.append(HumanMessage(content="Your previous output was not valid JSON. Return valid JSON only."))
                    continue
                raise LLMError(f"LLM request failed: {exc}") from exc
            content = response.content if isinstance(response.content, str) else str(response.content)
            try:
                return schema.model_validate_json(_extract_json(content))
            except (ValidationError, ValueError) as exc:
                last_error = exc
                logger.warning("Invalid structured output for %s (attempt %d)", schema.__name__, attempt + 1)
                messages += [
                    AIMessage(content=content),
                    HumanMessage(content=f"That JSON did not match the schema: {str(exc)[:800]}\nReturn corrected JSON only."),
                ]
        raise LLMError(f"Could not get valid {schema.__name__} output: {last_error}")
