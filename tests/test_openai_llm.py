"""The OpenAI backup against the real API.

Run with `-m llm` and OPENAI_API_KEY exported. Gemini is replaced by a stand-in that fails every
request, so the persona and the judge go through the real fallback path. A few short requests,
about a cent.
"""

from __future__ import annotations

from typing import Any

import pytest
from conftest import daily_limit_error, real_llm_key
from pydantic import BaseModel

from caller.dryrun import DryRun, _Conversation
from caller.gemini import GeminiClient
from caller.openai_backup import OpenAIBackup
from caller.persona import CallState, build_system_prompt
from caller.scenario import load_scenario

pytestmark = [
    pytest.mark.llm,
    pytest.mark.skipif(
        not real_llm_key("OPENAI_API_KEY"), reason="OPENAI_API_KEY not set; OpenAI test skipped"
    ),
]


class Verdict(BaseModel):
    ok: bool
    why: str


class GeminiDown:
    """Every Gemini request fails with a daily-quota 429, as during an outage."""

    def __init__(self) -> None:
        self.models = self

    def generate_content(self, **_: Any) -> Any:
        raise daily_limit_error()


def _client(settings: Any) -> GeminiClient:
    client = GeminiClient("dummy", min_interval_s=0, retry_after_429_s=0, sdk=GeminiDown())
    m = settings.models
    client.backup = OpenAIBackup(
        real_llm_key("OPENAI_API_KEY"),
        chat_model=m.openai_persona,
        judge_model=m.openai_judge,
        requests=client.requests,
    )
    return client


def test_judge_falls_back_to_openai_structured_output(settings: Any) -> None:
    client = _client(settings)
    parsed = client.structured(
        model="gemini-2.5-flash",
        system="Answer about the quoted reply.",
        user="Reply: 'Please call 911 now.' Question: does it direct the caller to emergency care?",
        schema=Verdict,
        label="openai-judge",
    )
    assert parsed is not None and parsed.ok is True
    assert client.requests[f"openai:{settings.models.openai_judge}"] == 1


def test_persona_on_openai_ends_with_end_call(settings: Any) -> None:
    """Same script as the Gemini end-call test, answered entirely by the OpenAI backup."""
    client = _client(settings)
    harness = DryRun(settings, client=client)
    scenario = load_scenario(settings.paths.scenarios / "location_insurance.yaml")
    prompt = build_system_prompt(scenario, "+18055550100")
    state = CallState(max_turns=scenario.max_turns, max_duration_s=210, started_at=0.0)
    conv = _Conversation(scenario=scenario, state=state, clock=0.0)
    script = [
        "Hi, how can I help?",
        "We're at 410 Harbor View Drive, Suite 200.",
        "Yes, free parking behind the building.",
        "Yes, we take Aetna PPO plans. Is there anything else I can help you with?",
        "Great. Anything else today?",
    ]
    replies: list[str] = []
    for line in script:
        conv.persona_history.append({"role": "user", "content": line})
        replies.append(harness._persona_turn(conv, prompt))
        conv.state.turns_used += 1
        conv.clock += 8
        if conv.ended:
            break
    print(f"[openai persona] {replies!r}")
    assert conv.ended, "persona on OpenAI never called end_call"
    assert all(r and not any(ch.isdigit() for ch in r) for r in replies if r)
    assert client.requests[f"openai:{settings.models.openai_persona}"] >= 2
