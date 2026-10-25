"""Gemini access for the batch commands: judge, calibration and the dry run.

The live call does not use this module; it goes through the LiveKit Google plugin. When
OPENAI_API_KEY is set, a request Gemini gives up on is tried once on OpenAI (openai_backup.py).

Free-tier quotas are requests per minute per model, so every request to a model waits until
at least `min_interval_s` has passed since the previous request to that same model. A 429
waits `retry_after_429_s` and retries once; if it is still rate limited, RateLimited is
raised and the caller logs it and moves on.
"""

from __future__ import annotations

import json
import logging
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, TypeVar
from zoneinfo import ZoneInfo

from google import genai
from google.genai import errors, types
from pydantic import BaseModel

from caller.config import Settings
from caller.openai_backup import OpenAIBackup

log = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)
STRUCTURED_ATTEMPTS = 2


class RateLimited(RuntimeError):
    """Still rate limited (HTTP 429) after one wait-and-retry."""


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    args: dict[str, Any]


@dataclass(frozen=True)
class Reply:
    text: str
    tool_calls: list[ToolCall] = field(default_factory=list)


def thinking_config_for(model: str, budget: int) -> types.ThinkingConfig:
    """Thinking settings that mean the same thing on both generations.

    Gemini 2.x takes a token budget. Gemini 3.x takes a level and rejects or ignores a budget,
    so a budget of 0 ("thinking off") becomes the lowest level, MINIMAL.
    """
    if model.startswith("gemini-2"):
        return types.ThinkingConfig(thinking_budget=budget)
    if budget == 0:
        return types.ThinkingConfig(thinking_level=types.ThinkingLevel.MINIMAL)
    return types.ThinkingConfig(thinking_level=types.ThinkingLevel.LOW)


def is_rate_limit(exc: BaseException) -> bool:
    return isinstance(exc, errors.APIError) and exc.code == 429


def _quota_violations(exc: BaseException) -> list[dict[str, Any]]:
    details = getattr(exc, "details", None)
    error = details.get("error", details) if isinstance(details, dict) else {}
    out: list[dict[str, Any]] = []
    for item in error.get("details", []) if isinstance(error, dict) else []:
        if isinstance(item, dict) and item.get("@type", "").endswith("QuotaFailure"):
            out += [v for v in item.get("violations", []) if isinstance(v, dict)]
    return out


def is_daily_quota(exc: BaseException) -> bool:
    """True when the 429 is a per-day cap, which no short wait will fix."""
    ids = [str(v.get("quotaId", "")) for v in _quota_violations(exc)]
    return any("PerDay" in i for i in ids) or "PerDay" in str(exc)


def quota_summary(exc: BaseException) -> str:
    """Short, key-free quota description, e.g. 'GenerateRequestsPerDay...-FreeTier=20'."""
    parts = [f"{v.get('quotaId', '?')}={v.get('quotaValue', '?')}" for v in _quota_violations(exc)]
    return ", ".join(parts) or str(exc)[:200]


def to_contents(messages: list[dict[str, Any]]) -> tuple[str, list[types.Content]]:
    """Role-based chat history to Gemini contents.

    Message shapes: {"role": "system"|"user", "content": str},
    {"role": "assistant", "content": str, "tool_calls": [{"id", "name", "args"}]} and
    {"role": "tool", "name": str, "tool_call_id": str, "content": str}.
    System messages are merged into the system instruction, as the LiveKit plugin does.
    """
    system: list[str] = []
    contents: list[types.Content] = []
    for m in messages:
        role = m["role"]
        if role == "system":
            system.append(str(m["content"]))
        elif role == "user":
            contents.append(types.Content(role="user", parts=[types.Part(text=str(m["content"]))]))
        elif role == "assistant":
            parts = [types.Part(text=str(m["content"]))] if m.get("content") else []
            parts += [
                types.Part(
                    function_call=types.FunctionCall(id=tc["id"], name=tc["name"], args=tc["args"])
                )
                for tc in m.get("tool_calls") or []
            ]
            if parts:
                contents.append(types.Content(role="model", parts=parts))
        elif role == "tool":
            response = types.Part.from_function_response(
                name=str(m["name"]), response={"result": m["content"]}
            )
            contents.append(types.Content(role="user", parts=[response]))
        else:
            raise ValueError(f"unknown message role {role!r}")
    return "\n\n".join(system), contents


def _parts(response: Any) -> list[types.Part]:
    candidates = getattr(response, "candidates", None) or []
    if not candidates or candidates[0].content is None:
        return []
    return list(candidates[0].content.parts or [])


def response_text(response: Any) -> str:
    return "".join(p.text for p in _parts(response) if p.text and not p.thought)


def parse_reply(response: Any) -> Reply:
    calls = [
        ToolCall(
            id=p.function_call.id or f"call_{i}",
            name=p.function_call.name or "",
            args=dict(p.function_call.args or {}),
        )
        for i, p in enumerate(_parts(response))
        if p.function_call is not None
    ]
    return Reply(text=response_text(response).strip(), tool_calls=calls)


class GeminiClient:
    def __init__(
        self,
        api_key: str,
        *,
        min_interval_s: float,
        retry_after_429_s: float,
        sdk: Any = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._sdk = sdk if sdk is not None else genai.Client(api_key=api_key)
        self.min_interval_s = min_interval_s
        self.retry_after_429_s = retry_after_429_s
        self._sleep = sleep
        self._clock = clock
        self._last_request: dict[str, float] = {}
        # Every request sent, per model, 429s included: what the quota dashboard sees.
        self.requests: Counter[str] = Counter()
        # Models whose per-day quota ran out during this run.
        self.exhausted: set[str] = set()
        # Optional OpenAI fallback, tried once per request after Gemini gives up.
        self.backup: OpenAIBackup | None = None

    def _throttle(self, model: str) -> None:
        last = self._last_request.get(model)
        if last is not None:
            wait = self.min_interval_s - (self._clock() - last)
            if wait > 0:
                self._sleep(wait)
        self._last_request[model] = self._clock()

    def generate(self, model: str, contents: Any, config: types.GenerateContentConfig) -> Any:
        """One request with throttling and a single wait-and-retry on a per-minute 429.

        A per-day 429 is not retried: the model is marked exhausted and every later request to
        it in this run fails fast without being sent.
        """
        if model in self.exhausted:
            raise RateLimited(f"{model} daily quota already exhausted in this run; not sending")
        for attempt in (1, 2):
            self._throttle(model)
            self.requests[model] += 1
            try:
                return self._sdk.models.generate_content(
                    model=model, contents=contents, config=config
                )
            except Exception as exc:
                if not is_rate_limit(exc):
                    raise
                quota = quota_summary(exc)
                if is_daily_quota(exc):
                    self.exhausted.add(model)
                    raise RateLimited(f"{model} daily quota exhausted: {quota}") from exc
                if attempt == 2:
                    raise RateLimited(
                        f"{model} still rate limited after one retry: {quota}"
                    ) from exc
                log.warning(
                    "429 from %s (%s); waiting %.0fs, then retrying once",
                    model,
                    quota,
                    self.retry_after_429_s,
                )
                self._sleep(self.retry_after_429_s)
        raise AssertionError("unreachable")

    def structured(
        self,
        *,
        model: str,
        system: str,
        user: str,
        schema: type[T],
        label: str,
        temperature: float = 0.0,
    ) -> T | None:
        """JSON output constrained to `schema`. One retry on malformed output, then None.

        A RateLimited request is not retried again here; it is logged and skipped.
        """
        config = types.GenerateContentConfig(
            system_instruction=system,
            temperature=temperature,
            response_mime_type="application/json",
            response_json_schema=schema.model_json_schema(),
        )
        for attempt in range(1, STRUCTURED_ATTEMPTS + 1):
            try:
                response = self.generate(model, user, config)
                return schema.model_validate_json(response_text(response))
            except RateLimited as exc:
                log.error("%s: %s", label, exc)
                break
            except Exception as exc:  # malformed JSON, schema mismatch, empty reply, API error
                log.warning("%s: Gemini call failed on attempt %d: %s", label, attempt, exc)
        return self._structured_backup(system, user, schema, label, temperature)

    def _structured_backup(
        self, system: str, user: str, schema: type[T], label: str, temperature: float
    ) -> T | None:
        if self.backup is None:
            log.error("%s: Gemini gave up and no OpenAI backup is set; skipping", label)
            return None
        log.warning("%s: Gemini gave up; trying OpenAI %s", label, self.backup.judge_model)
        try:
            return self.backup.structured(
                system=system, user=user, schema=schema, temperature=temperature
            )
        except Exception as exc:
            log.error("%s: OpenAI backup failed too: %s; skipping", label, exc)
            return None

    def chat(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        temperature: float,
        max_output_tokens: int,
        tools: list[dict[str, Any]] | None = None,
        thinking_budget: int | None = None,
    ) -> Reply:
        system, contents = to_contents(messages)
        config = types.GenerateContentConfig(
            system_instruction=system or None,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
            tools=[
                types.Tool(
                    function_declarations=[
                        types.FunctionDeclaration.model_validate(t) for t in tools
                    ]
                )
            ]
            if tools
            else None,
            # We run tools ourselves, the same way the live agent does.
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            thinking_config=thinking_config_for(model, thinking_budget)
            if thinking_budget is not None
            else None,
        )
        try:
            return parse_reply(self.generate(model, contents, config))
        except Exception as exc:
            if self.backup is None:
                raise
            log.warning(
                "chat: %s failed (%s); trying OpenAI %s", model, exc, self.backup.chat_model
            )
            text, calls = self.backup.chat(
                messages=messages,
                temperature=temperature,
                max_output_tokens=max_output_tokens,
                tools=tools,
            )
            return Reply(text=text, tool_calls=[ToolCall(i, n, a) for i, n, a in calls])


# Usage log
# Gemini daily quotas reset at midnight Pacific, so usage is grouped by Pacific date.

PACIFIC = ZoneInfo("America/Los_Angeles")


def pacific_date(now: datetime | None = None) -> str:
    return (now or datetime.now(PACIFIC)).astimezone(PACIFIC).date().isoformat()


def usage_path(settings: Settings) -> Path:
    return settings.paths.runs / "gemini_usage.jsonl"


def record_usage(path: Path, command: str, requests: Counter[str] | dict[str, int]) -> None:
    if not requests:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    line = {"pacific_date": pacific_date(), "command": command, "requests": dict(requests)}
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(line) + "\n")


def usage_on(path: Path, day: str | None = None) -> Counter[str]:
    """Requests per model logged for one Pacific day (today by default)."""
    day = day or pacific_date()
    total: Counter[str] = Counter()
    if not path.exists():
        return total
    for row in path.read_text(encoding="utf-8").splitlines():
        if row.strip():
            entry = json.loads(row)
            if entry["pacific_date"] == day:
                total.update(entry["requests"])
    return total


def format_usage(this_run: Counter[str], today: Counter[str]) -> str:
    run = ", ".join(f"{m} {n}" for m, n in sorted(this_run.items())) or "none"
    day = ", ".join(f"{m} {n}" for m, n in sorted(today.items())) or "none"
    return f"LLM requests this run: {run}. Today ({pacific_date()} Pacific): {day}."


def make_gemini(settings: Settings) -> GeminiClient:
    client = GeminiClient(
        settings.secrets.google_api_key,
        min_interval_s=settings.gemini.min_request_interval_s,
        retry_after_429_s=settings.gemini.retry_after_429_s,
    )
    if settings.secrets.openai_api_key:
        client.backup = OpenAIBackup(
            settings.secrets.openai_api_key,
            chat_model=settings.models.openai_persona,
            judge_model=settings.models.openai_judge,
            requests=client.requests,
        )
    return client
