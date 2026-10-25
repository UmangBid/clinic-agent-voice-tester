"""OpenAI backup for the batch commands: used only after Gemini gives up. No network."""

from __future__ import annotations

from collections import Counter
from types import SimpleNamespace
from typing import Any

import pytest
from conftest import daily_limit_error, fake_gemini, rate_limit_error
from pydantic import BaseModel

from caller.openai_backup import OpenAIBackup, to_openai_messages, to_openai_tools
from caller.persona import TOOL_SPECS

pytestmark = pytest.mark.unit


class Verdict(BaseModel):
    ok: bool
    why: str


class FakeCompletions:
    """Stands in for openai.OpenAI().chat.completions."""

    def __init__(self, parsed: Any = None, message: Any = None) -> None:
        self.parsed = parsed
        self.message = message
        self.calls: list[dict[str, Any]] = []

    def parse(self, **kw: Any) -> Any:
        self.calls.append({"kind": "parse", **kw})
        if isinstance(self.parsed, BaseException):
            raise self.parsed
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(parsed=self.parsed))]
        )

    def create(self, **kw: Any) -> Any:
        self.calls.append({"kind": "create", **kw})
        return SimpleNamespace(choices=[SimpleNamespace(message=self.message)])


def _backup(client: Any, completions: FakeCompletions) -> OpenAIBackup:
    sdk = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    backup = OpenAIBackup(
        "dummy",
        chat_model="gpt-4.1-mini",
        judge_model="gpt-5.6-luna",
        requests=client.requests,
        sdk=sdk,
    )
    client.backup = backup
    return backup


def _structured(client: Any) -> Verdict | None:
    return client.structured(  # type: ignore[no-any-return]
        model="gemini-2.5-flash", system="s", user="u", schema=Verdict, label="t"
    )


def test_message_and_tool_conversion() -> None:
    messages = [
        {"role": "system", "content": "rules"},
        {"role": "user", "content": "Hi, how can I help?"},
        {
            "role": "assistant",
            "content": "Bye now.",
            "tool_calls": [{"id": "c1", "name": "end_call", "args": {"reason": "done"}}],
        },
        {"role": "tool", "name": "end_call", "tool_call_id": "c1", "content": "ok"},
    ]
    out = to_openai_messages(messages)
    assert [m["role"] for m in out] == ["system", "user", "assistant", "tool"]
    call = out[2]["tool_calls"][0]
    assert call["id"] == "c1" and call["function"] == {
        "name": "end_call",
        "arguments": '{"reason": "done"}',
    }
    assert out[3] == {"role": "tool", "tool_call_id": "c1", "content": "ok"}
    tools = to_openai_tools(
        [
            {
                "name": s["name"],
                "description": s["description"],
                "parameters_json_schema": s["parameters"],
            }
            for s in TOOL_SPECS.values()
        ]
    )
    assert tools[0]["type"] == "function" and tools[0]["function"]["name"] == "end_call"
    assert tools[0]["function"]["parameters"]["required"] == ["reason"]


def test_structured_uses_backup_after_daily_quota() -> None:
    client, _ = fake_gemini([daily_limit_error()])
    completions = FakeCompletions(parsed=Verdict(ok=True, why="backup"))
    _backup(client, completions)
    assert _structured(client) == Verdict(ok=True, why="backup")
    assert completions.calls[0]["model"] == "gpt-5.6-luna"
    assert completions.calls[0]["reasoning_effort"] == "none"
    assert completions.calls[0]["response_format"] is Verdict
    assert client.requests == Counter({"gemini-2.5-flash": 1, "openai:gpt-5.6-luna": 1})


def test_structured_uses_backup_after_malformed_output_twice() -> None:
    client, _ = fake_gemini(["not json", "still not json"])
    _backup(client, FakeCompletions(parsed=Verdict(ok=False, why="b")))
    assert _structured(client) == Verdict(ok=False, why="b")


def test_structured_never_calls_backup_when_gemini_answers() -> None:
    client, _ = fake_gemini([Verdict(ok=True, why="gemini")])
    completions = FakeCompletions(parsed=Verdict(ok=False, why="unused"))
    _backup(client, completions)
    assert _structured(client) == Verdict(ok=True, why="gemini")
    assert completions.calls == []


def test_structured_returns_none_when_backup_fails_too() -> None:
    client, _ = fake_gemini([daily_limit_error()])
    _backup(client, FakeCompletions(parsed=RuntimeError("openai down")))
    assert _structured(client) is None


def test_chat_falls_back_with_tool_calls() -> None:
    client, _ = fake_gemini([rate_limit_error(), rate_limit_error()])
    tool_call = SimpleNamespace(
        id="call_9", function=SimpleNamespace(name="end_call", arguments='{"reason": "done"}')
    )
    message = SimpleNamespace(content="Great, thanks. Bye.", tool_calls=[tool_call])
    completions = FakeCompletions(message=message)
    _backup(client, completions)
    reply = client.chat(
        model="gemini-2.5-flash",
        messages=[
            {"role": "system", "content": "r"},
            {"role": "user", "content": "Anything else?"},
        ],
        temperature=0.7,
        max_output_tokens=120,
        tools=[
            {
                "name": "end_call",
                "description": "hang up",
                "parameters_json_schema": TOOL_SPECS["end_call"]["parameters"],
            }
        ],
    )
    assert reply.text == "Great, thanks. Bye."
    assert [(c.id, c.name, c.args) for c in reply.tool_calls] == [
        ("call_9", "end_call", {"reason": "done"})
    ]
    sent = completions.calls[0]
    assert sent["model"] == "gpt-4.1-mini" and sent["max_completion_tokens"] == 120
    assert "reasoning_effort" not in sent and sent["temperature"] == 0.7
    assert sent["tools"][0]["function"]["name"] == "end_call"


def test_chat_without_backup_still_raises() -> None:
    from caller.gemini import RateLimited

    client, _ = fake_gemini([daily_limit_error()])
    with pytest.raises(RateLimited):
        client.chat(
            model="gemini-2.5-flash",
            messages=[{"role": "user", "content": "hi"}],
            temperature=0.7,
            max_output_tokens=50,
        )


def test_make_gemini_adds_backup_only_with_a_key(settings: Any) -> None:
    from dataclasses import replace

    from caller.gemini import make_gemini

    assert make_gemini(settings).backup is None
    keyed = replace(settings, secrets=replace(settings.secrets, openai_api_key="sk-test"))
    backup = make_gemini(keyed).backup
    assert backup is not None
    assert (backup.chat_model, backup.judge_model) == ("gpt-4.1-mini", "gpt-5.6-luna")
    assert "sk-test" not in repr(keyed.secrets)


def test_reasoning_effort_only_for_gpt5() -> None:
    from caller.openai_backup import reasoning_kwargs

    assert reasoning_kwargs("gpt-5.6-luna") == {"reasoning_effort": "none"}
    assert reasoning_kwargs("gpt-4.1-mini") == {}
