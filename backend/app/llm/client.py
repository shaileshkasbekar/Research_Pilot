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
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from app.config import get_settings

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

REASONING_MODELS = ("gpt-oss", "qwen3")
REASONING_TOKEN_HEADROOM = 1000


class LLMError(Exception):
    pass


# ---------------------------------------------------------------- per-run usage + cancellation
# The graph and the LLM service are shared by all runs, and runs execute on worker threads.
# A ContextVar gives every run its own accumulator: LangGraph copies the context into the
# threads that execute nodes, and the dict inside it is shared, so all calls of one run add up.
_run_scope: ContextVar[dict | None] = ContextVar("llm_run_scope", default=None)


def empty_usage() -> dict:
    return {"calls": 0, "input_tokens": 0, "output_tokens": 0, "total_tokens": 0, "by_model": {}}


@contextmanager
def usage_scope(cancel_check: Callable[[], bool] | None = None) -> Iterator[dict]:
    """Collect token usage of every LLM call made inside the block (one research run)."""
    scope = {"usage": empty_usage(), "cancel_check": cancel_check}
    token = _run_scope.set(scope)
    try:
        yield scope["usage"]
    finally:
        _run_scope.reset(token)


def record_usage(model: str, usage: dict | None) -> None:
    scope = _run_scope.get()
    if scope is None or not usage:
        return
    acc = scope["usage"]
    inp = int(usage.get("input_tokens") or 0)
    out = int(usage.get("output_tokens") or 0)
    total = int(usage.get("total_tokens") or (inp + out))
    acc["calls"] += 1
    acc["input_tokens"] += inp
    acc["output_tokens"] += out
    acc["total_tokens"] += total
    m = acc["by_model"].setdefault(model, {"calls": 0, "total_tokens": 0})
    m["calls"] += 1
    m["total_tokens"] += total


def add_usage(a: dict | None, b: dict | None) -> dict:
    """Sum two usage dicts (used to total follow-up rounds)."""
    out = empty_usage()
    for src in (a or {}, b or {}):
        for k in ("calls", "input_tokens", "output_tokens", "total_tokens"):
            out[k] += int(src.get(k) or 0)
        for model, v in (src.get("by_model") or {}).items():
            m = out["by_model"].setdefault(model, {"calls": 0, "total_tokens": 0})
            m["calls"] += int(v.get("calls") or 0)
            m["total_tokens"] += int(v.get("total_tokens") or 0)
    return out


def check_run_cancelled() -> None:
    """Stop before spending tokens on a run the user already cancelled."""
    scope = _run_scope.get()
    if scope and scope.get("cancel_check") and scope["cancel_check"]():
        from app.graph.deps import RunCancelled

        raise RunCancelled()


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
        model = self.settings.groq_fast_model if fast else self.settings.groq_model
        for attempt in range(2):
            check_run_cancelled()
            try:
                response = self._chat(fast, max_tokens).invoke(messages)
            except Exception as exc:  # noqa: BLE001 - Groq raises various error types
                # Groq returns 400 json_validate_failed when the model emits invalid JSON.
                if "json_validate_failed" in str(exc) and attempt == 0:
                    last_error = exc
                    messages.append(HumanMessage(content="Your previous output was not valid JSON. Return valid JSON only."))
                    continue
                raise LLMError(f"LLM request failed: {exc}") from exc
            record_usage(model, getattr(response, "usage_metadata", None))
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
