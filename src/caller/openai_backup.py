"""OpenAI as the last fallback for the batch commands (judge, calibration, dry run).

Used only when OPENAI_API_KEY is set and Gemini has failed for a request: rate limited, out of
daily quota, or erroring after its own retry. Chat Completions only, with the same message
shapes and Reply type as the Gemini path, so callers do not care which provider answered.
"""

from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING, Any, TypeVar

import openai
from pydantic import BaseModel

if TYPE_CHECKING:
    from collections import Counter

log = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

# Prefix so usage logs and the request counter keep providers apart.
USAGE_PREFIX = "openai:"


def reasoning_kwargs(model: str) -> dict[str, Any]:
    """GPT-5 models reason by default and then reject temperature. Effort "none" keeps replies
    fast and temperature accepted, the same setting the LiveKit plugin uses on live calls."""
    return {"reasoning_effort": "none"} if model.startswith("gpt-5") else {}


def to_openai_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Our role-based history (see gemini.to_contents) in Chat Completions form."""
    out: list[dict[str, Any]] = []
    for m in messages:
        role = m["role"]
        if role in ("system", "user"):
            out.append({"role": role, "content": str(m["content"])})
        elif role == "assistant":
            msg: dict[str, Any] = {"role": "assistant", "content": m.get("content") or None}
            calls = m.get("tool_calls") or []
            if calls:
                msg["tool_calls"] = [
                    {
                        "id": tc["id"],
                        "type": "function",
                        "function": {"name": tc["name"], "arguments": json.dumps(tc["args"])},
                    }
                    for tc in calls
                ]
            if msg["content"] is not None or calls:
                out.append(msg)
        elif role == "tool":
            out.append(
                {"role": "tool", "tool_call_id": m["tool_call_id"], "content": str(m["content"])}
            )
        else:
            raise ValueError(f"unknown message role {role!r}")
    return out


def to_openai_tools(tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Gemini-style declarations ({name, description, parameters_json_schema}) to OpenAI tools."""
    return [
        {
            "type": "function",
            "function": {
                "name": t["name"],
                "description": t["description"],
                "parameters": t["parameters_json_schema"],
            },
        }
        for t in tools
    ]


class OpenAIBackup:
    def __init__(
        self,
        api_key: str,
        *,
        chat_model: str,
        judge_model: str,
        requests: Counter[str],
        sdk: Any = None,
    ) -> None:
        # Any: tests pass a stand-in, and our dict messages match the typed params at runtime.
        self._sdk: Any = sdk if sdk is not None else openai.OpenAI(api_key=api_key, max_retries=2)
        self.chat_model = chat_model
        self.judge_model = judge_model
        # Shared with the Gemini client so one usage line covers both providers.
        self.requests = requests

    def structured(self, *, system: str, user: str, schema: type[T], temperature: float) -> T:
        self.requests[USAGE_PREFIX + self.judge_model] += 1
        completion = self._sdk.chat.completions.parse(
            model=self.judge_model,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            response_format=schema,
            temperature=temperature,
            **reasoning_kwargs(self.judge_model),
        )
        parsed = completion.choices[0].message.parsed
        if parsed is None:
            raise ValueError("OpenAI returned no parsed output (refusal or empty reply)")
        return parsed  # type: ignore[no-any-return]

    def chat(
        self,
        *,
        messages: list[dict[str, Any]],
        temperature: float,
        max_output_tokens: int,
        tools: list[dict[str, Any]] | None,
    ) -> tuple[str, list[tuple[str, str, dict[str, Any]]]]:
        """Returns (text, [(call_id, name, args)]); the caller wraps it in a Reply."""
        self.requests[USAGE_PREFIX + self.chat_model] += 1
        kwargs: dict[str, Any] = reasoning_kwargs(self.chat_model)
        if tools:
            kwargs["tools"] = to_openai_tools(tools)
        completion = self._sdk.chat.completions.create(
            model=self.chat_model,
            messages=to_openai_messages(messages),
            temperature=temperature,
            max_completion_tokens=max_output_tokens,
            **kwargs,
        )
        message = completion.choices[0].message
        calls = [
            (tc.id, tc.function.name, json.loads(tc.function.arguments or "{}"))
            for tc in message.tool_calls or []
            if getattr(tc, "function", None) is not None
        ]
        return (message.content or "").strip(), calls
