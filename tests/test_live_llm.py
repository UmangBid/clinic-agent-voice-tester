"""The live call's LLM chain (LiveKit Google plugin, FallbackAdapter) against the real Gemini API.

The batch commands talk to Gemini through google-genai directly, so they never exercised the
plugin path, which can break on its own (for example a deadline Gemini rejects). One
short request per model, no OpenAI in the chain, so a Gemini failure fails the test instead of
falling back silently. Each model is called with the connect options the FallbackAdapter gives
an attempt, since the adapter's attempt timeout becomes the Gemini deadline.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest
from conftest import real_llm_key
from livekit.agents import DEFAULT_API_CONNECT_OPTIONS, APIConnectOptions, llm

import caller.agent as agent_mod
from caller.persona import build_system_prompt
from caller.scenario import load_scenario

pytestmark = [
    pytest.mark.llm,
    pytest.mark.skipif(not real_llm_key(), reason="GOOGLE_API_KEY not set; LLM tests skipped"),
]


def _attempt_options(chain: llm.FallbackAdapter) -> APIConnectOptions:
    """What the adapter passes each LLM it tries, so the plugin sees a live call's timeout."""
    return replace(
        DEFAULT_API_CONNECT_OPTIONS,
        max_retry=chain._max_retry_per_llm,  # type: ignore[attr-defined]
        timeout=chain._attempt_timeout,  # type: ignore[attr-defined]
        retry_interval=chain._retry_interval,  # type: ignore[attr-defined]
    )


async def _reply(model: llm.LLM, chat_ctx: llm.ChatContext, conn_options: APIConnectOptions) -> str:
    text = ""
    async with model.chat(chat_ctx=chat_ctx, conn_options=conn_options) as stream:
        async for chunk in stream:
            if chunk.delta and chunk.delta.content:
                text += chunk.delta.content
    return text.strip()


def _ctx(settings: Any) -> llm.ChatContext:
    scenario = load_scenario(settings.paths.scenarios / "book_routine.yaml")
    ctx = llm.ChatContext()
    ctx.add_message(role="system", content=build_system_prompt(scenario, "+18055550100"))
    ctx.add_message(role="user", content="Thanks for calling, how can I help you today?")
    return ctx


async def test_each_gemini_model_answers_through_the_plugin(settings: Any) -> None:
    gemini_only = replace(settings, secrets=replace(settings.secrets, openai_api_key=""))
    chain = agent_mod.build_llm(gemini_only)
    assert isinstance(chain, llm.FallbackAdapter)
    options = _attempt_options(chain)
    for model in chain._llm_instances:  # type: ignore[attr-defined]
        text = await _reply(model, _ctx(settings), options)
        print(f"[{model.model}] {text!r}")
        assert text, f"{model.model} returned nothing"
    await chain.aclose()
