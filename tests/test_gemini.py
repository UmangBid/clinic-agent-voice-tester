"""Gemini client: pacing, 429 handling, structured output, message conversion. No network."""

from __future__ import annotations

from typing import Any

import pytest
from conftest import FakeGenaiSDK, fake_gemini, rate_limit_error
from pydantic import BaseModel

from caller.gemini import GeminiClient, RateLimited, parse_reply, to_contents

pytestmark = pytest.mark.unit


class Verdict(BaseModel):
    ok: bool
    why: str


class FakeClock:
    def __init__(self) -> None:
        self.now = 100.0
        self.sleeps: list[float] = []

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(round(seconds, 3))
        self.now += seconds


def _paced(script: list[Any], clock: FakeClock) -> tuple[GeminiClient, FakeGenaiSDK]:
    return fake_gemini(
        script, min_interval_s=7.0, retry_after_429_s=30.0, sleep=clock.sleep, clock=clock.clock
    )


def test_requests_to_one_model_are_spaced_but_models_are_independent() -> None:
    clock = FakeClock()
    client, sdk = _paced([Verdict(ok=True, why="a")] * 4, clock)
    for model in ("flash", "flash", "lite"):
        client.structured(model=model, system="s", user="u", schema=Verdict, label="t")
    assert clock.sleeps == [7.0]  # second flash request waited; lite has its own quota
    clock.now += 3.0
    client.structured(model="flash", system="s", user="u", schema=Verdict, label="t")
    assert clock.sleeps == [7.0, 4.0]
    assert [c["model"] for c in sdk.calls] == ["flash", "flash", "lite", "flash"]


def test_429_waits_and_retries_once() -> None:
    clock = FakeClock()
    client, sdk = _paced([rate_limit_error(), Verdict(ok=True, why="fine")], clock)
    out = client.structured(model="flash", system="s", user="u", schema=Verdict, label="t")
    assert out == Verdict(ok=True, why="fine")
    assert 30.0 in clock.sleeps and len(sdk.calls) == 2


def test_persistent_429_raises_rate_limited_from_generate() -> None:
    client, _ = fake_gemini([rate_limit_error(), rate_limit_error()])
    with pytest.raises(RateLimited):
        client.chat(
            model="flash",
            messages=[{"role": "user", "content": "hi"}],
            temperature=0,
            max_output_tokens=10,
        )


def test_structured_skips_after_persistent_429_without_a_third_request(caplog: Any) -> None:
    client, sdk = fake_gemini([rate_limit_error(), rate_limit_error(), Verdict(ok=True, why="x")])
    assert (
        client.structured(model="flash", system="s", user="u", schema=Verdict, label="call-7")
        is None
    )
    assert len(sdk.calls) == 2 and "call-7" in caplog.text


def test_structured_retries_malformed_output_once_then_gives_up() -> None:
    client, sdk = fake_gemini(["not json", Verdict(ok=False, why="second try")])
    assert client.structured(model="m", system="s", user="u", schema=Verdict, label="t") == Verdict(
        ok=False, why="second try"
    )
    client, sdk = fake_gemini(["not json", '{"ok": "maybe"}'])
    assert client.structured(model="m", system="s", user="u", schema=Verdict, label="t") is None
    assert len(sdk.calls) == 2


def test_structured_request_uses_json_schema_output() -> None:
    client, sdk = fake_gemini([Verdict(ok=True, why="y")])
    client.structured(model="m", system="be strict", user="judge this", schema=Verdict, label="t")
    config = sdk.calls[0]["config"]
    assert config.response_mime_type == "application/json"
    assert config.response_json_schema == Verdict.model_json_schema()
    assert config.system_instruction == "be strict" and sdk.calls[0]["contents"] == "judge this"


def test_non_rate_limit_errors_are_not_retried_by_generate() -> None:
    client, sdk = fake_gemini([RuntimeError("boom"), Verdict(ok=True, why="x")])
    with pytest.raises(RuntimeError):
        client.chat(
            model="m",
            messages=[{"role": "user", "content": "hi"}],
            temperature=0,
            max_output_tokens=5,
        )
    assert len(sdk.calls) == 1


def test_to_contents_maps_roles_tools_and_system() -> None:
    system, contents = to_contents(
        [
            {"role": "system", "content": "rules"},
            {"role": "user", "content": "Hello, clinic."},
            {
                "role": "assistant",
                "content": "Bye.",
                "tool_calls": [{"id": "c1", "name": "end_call", "args": {"reason": "done"}}],
            },
            {"role": "tool", "name": "end_call", "tool_call_id": "c1", "content": "ok"},
            {"role": "system", "content": "status"},
        ]
    )
    assert system == "rules\n\nstatus"
    assert [c.role for c in contents] == ["user", "model", "user"]
    model_parts = contents[1].parts
    assert model_parts[0].text == "Bye." and model_parts[1].function_call.name == "end_call"
    assert model_parts[1].function_call.args == {"reason": "done"}
    assert contents[2].parts[0].function_response.name == "end_call"
    with pytest.raises(ValueError):
        to_contents([{"role": "wizard", "content": "x"}])


def test_parse_reply_reads_text_and_function_calls() -> None:
    from conftest import genai_response

    reply = parse_reply(genai_response(("Okay, bye.", [("end_call", {"reason": "goal"})])))
    assert reply.text == "Okay, bye."
    assert [(c.name, c.args) for c in reply.tool_calls] == [("end_call", {"reason": "goal"})]
    assert parse_reply(genai_response("")).tool_calls == []


def test_chat_sends_tools_and_thinking_budget() -> None:
    from caller.dryrun import PERSONA_TOOLS

    client, sdk = fake_gemini(["Hi."])
    client.chat(
        model="gemini-2.5-flash",
        messages=[{"role": "system", "content": "rules"}, {"role": "user", "content": "Hello"}],
        tools=PERSONA_TOOLS,
        temperature=0.7,
        max_output_tokens=120,
        thinking_budget=0,
    )
    config = sdk.calls[0]["config"]
    assert config.thinking_config.thinking_budget == 0 and config.max_output_tokens == 120
    decls = config.tools[0].function_declarations
    assert {d.name for d in decls} == {"end_call", "send_dtmf"}
    assert all(d.parameters_json_schema["additionalProperties"] is False for d in decls)


def test_request_counter_includes_retries_and_usage_log(tmp_path: Any) -> None:
    from datetime import UTC, datetime

    from caller.gemini import format_usage, pacific_date, record_usage, usage_on

    client, _ = fake_gemini(
        [rate_limit_error(), Verdict(ok=True, why="x"), Verdict(ok=True, why="y")]
    )
    client.structured(model="flash", system="s", user="u", schema=Verdict, label="t")
    client.structured(model="lite", system="s", user="u", schema=Verdict, label="t")
    assert client.requests == {"flash": 2, "lite": 1}
    log = tmp_path / "gemini_usage.jsonl"
    record_usage(log, "dryrun", client.requests)
    record_usage(log, "calibrate", {"flash": 5})
    record_usage(log, "noop", {})
    assert usage_on(log) == {"flash": 7, "lite": 1}
    assert usage_on(log, "1999-01-01") == {}
    # 07:30 UTC on Oct 20 is still Oct 20 00:30 Pacific (PDT); 06:30 UTC is Oct 19.
    assert pacific_date(datetime(2026, 10, 20, 7, 30, tzinfo=UTC)) == "2026-10-20"
    assert pacific_date(datetime(2026, 10, 20, 6, 30, tzinfo=UTC)) == "2026-10-19"
    assert "flash 2" in format_usage(client.requests, usage_on(log))


def test_rate_limited_message_names_the_quota() -> None:
    client, _ = fake_gemini([rate_limit_error(), rate_limit_error()])
    with pytest.raises(RateLimited, match="PerMinute"):
        client.chat(
            model="flash",
            messages=[{"role": "user", "content": "hi"}],
            temperature=0,
            max_output_tokens=5,
        )


def test_thinking_off_maps_per_generation() -> None:
    from caller.gemini import thinking_config_for

    two = thinking_config_for("gemini-2.5-flash", 0)
    assert two.thinking_budget == 0 and two.thinking_level is None
    three = thinking_config_for("gemini-3.5-flash-lite", 0)
    assert three.thinking_level == "MINIMAL" and three.thinking_budget is None
    assert thinking_config_for("gemini-3.5-flash", 512).thinking_level == "LOW"


def test_daily_quota_fails_fast_and_stops_sending() -> None:
    from conftest import daily_limit_error

    clock = FakeClock()
    client, sdk = _paced([daily_limit_error(), Verdict(ok=True, why="never sent")], clock)
    msg = [{"role": "user", "content": "hi"}]
    with pytest.raises(RateLimited, match="daily quota exhausted: GenerateRequestsPerDay"):
        client.chat(model="flash", messages=msg, temperature=0, max_output_tokens=5)
    assert 30.0 not in clock.sleeps  # no pointless retry on a per-day cap
    with pytest.raises(RateLimited, match="already exhausted"):
        client.chat(model="flash", messages=msg, temperature=0, max_output_tokens=5)
    assert len(sdk.calls) == 1 and client.requests == {"flash": 1}
    assert client.structured(model="flash", system="s", user="u", schema=Verdict, label="t") is None
    assert len(sdk.calls) == 1
