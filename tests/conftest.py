"""Test harness that makes telephony impossible.

Everything here is autouse: every test, whether it asks or not, runs with
- SIP participant creation, SIP transfer and agent dispatch raising AssertionError,
- the Twilio REST client replaced by one that refuses Calls and Messages,
- outbound network connections blocked (loopback is allowed, so asyncio works on Windows),
- dummy env vars so config loads without a real .env.

Only tests marked @pytest.mark.llm get network access, and only to the LLM API hosts.
"""

from __future__ import annotations

import os
import socket
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]

# Set before any `caller` import: agent.py loads .env with override=False and AgentServer
# reads LIVEKIT_* at construction, so these dummies always win over a real .env.
DUMMY_ENV = {
    "LIVEKIT_URL": "wss://dummy.invalid",
    "LIVEKIT_API_KEY": "dummy-key",
    "LIVEKIT_API_SECRET": "dummy-secret-dummy-secret-dummy-secret",
    "LIVEKIT_SIP_OUTBOUND_TRUNK_ID": "ST_dummy",
    "CALLER_ID_NUMBER": "+18055550100",
    "DEEPGRAM_API_KEY": "dummy",
    "GOOGLE_API_KEY": "dummy",
    # Empty wins over a real .env (override=False), so no offline test can build an OpenAI client.
    "OPENAI_API_KEY": "",
    # No pacing in tests; LLM tests put the real 12 s back (see block_network).
    "GEMINI_MIN_INTERVAL_S": "0",
    "GEMINI_RETRY_AFTER_429_S": "0",
    "CARTESIA_API_KEY": "dummy",
    "TWILIO_ACCOUNT_SID": "ACdummy",
    "TWILIO_AUTH_TOKEN": "dummy",
    "MAX_CALLS_PER_RUN": "20",
    "MAX_CALLS_TOTAL": "26",
    "SPEND_CAP_USD": "15",
    "MAX_CALL_SECONDS": "210",
    "COOLDOWN_SECONDS": "25",
}
_REAL_LLM_KEYS = {k: os.environ.get(k, "") for k in ("GOOGLE_API_KEY", "OPENAI_API_KEY")}
# Paid-tier keys can pace faster; honor an explicit setting, default to a safe 12 s.
_REAL_INTERVAL = os.environ.get("GEMINI_MIN_INTERVAL_S", "") or "12"
os.environ.update(DUMMY_ENV)
os.environ.pop("CALLER_KILL", None)

sys.path.insert(0, str(REPO_ROOT / "src"))

TELEPHONY_BLOCKED = "telephony blocked in tests"
LLM_HOSTS = ("generativelanguage.googleapis.com", "api.openai.com")


# Telephony


def _blocked(*_: Any, **__: Any) -> Any:
    raise AssertionError(TELEPHONY_BLOCKED)


async def _blocked_async(*_: Any, **__: Any) -> Any:
    raise AssertionError(TELEPHONY_BLOCKED)


class BlockedTwilioClient:
    """Stand-in for twilio.rest.Client. Any Calls or Messages access raises."""

    def __init__(self, *_: Any, **__: Any) -> None:
        pass

    def __getattr__(self, name: str) -> Any:
        raise AssertionError(f"{TELEPHONY_BLOCKED}: twilio Client.{name}")


@pytest.fixture(autouse=True)
def block_telephony(monkeypatch: pytest.MonkeyPatch) -> None:
    from livekit.api import agent_dispatch_service, sip_service

    monkeypatch.setattr(sip_service.SipService, "create_sip_participant", _blocked_async)
    monkeypatch.setattr(sip_service.SipService, "transfer_sip_participant", _blocked_async)
    monkeypatch.setattr(
        agent_dispatch_service.AgentDispatchService, "create_dispatch", _blocked_async
    )

    import twilio.rest

    monkeypatch.setattr(twilio.rest, "Client", BlockedTwilioClient)
    import caller.sms

    monkeypatch.setattr(caller.sms, "Client", BlockedTwilioClient)


# Network

_real_connect = socket.socket.connect
_real_connect_ex = socket.socket.connect_ex
_real_getaddrinfo = socket.getaddrinfo


def _is_loopback(address: Any) -> bool:
    host = address[0] if isinstance(address, tuple) else address
    return host in ("127.0.0.1", "::1", "localhost") or isinstance(address, (str, bytes))


def _guarded_connect(self: socket.socket, address: Any) -> Any:
    if not _is_loopback(address):
        raise AssertionError(f"network blocked in tests: connect to {address!r}")
    return _real_connect(self, address)


def _guarded_connect_ex(self: socket.socket, address: Any) -> Any:
    if not _is_loopback(address):
        raise AssertionError(f"network blocked in tests: connect to {address!r}")
    return _real_connect_ex(self, address)


def _guarded_getaddrinfo(host: Any, *args: Any, **kwargs: Any) -> Any:
    if host not in (None, "localhost", "127.0.0.1", "::1"):
        raise AssertionError(f"network blocked in tests: resolve {host!r}")
    return _real_getaddrinfo(host, *args, **kwargs)


def _llm_only_getaddrinfo(host: Any, *args: Any, **kwargs: Any) -> Any:
    if host not in (None, "localhost", "127.0.0.1", "::1", *LLM_HOSTS):
        raise AssertionError(f"llm tests may only reach {LLM_HOSTS}, not {host!r}")
    return _real_getaddrinfo(host, *args, **kwargs)


@pytest.fixture(autouse=True)
def block_network(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    if request.node.get_closest_marker("llm"):
        # DNS is the gate: only the LLM hosts resolve, so nothing else can be reached.
        monkeypatch.setattr(socket, "getaddrinfo", _llm_only_getaddrinfo)
        for key, value in _REAL_LLM_KEYS.items():
            if value:
                monkeypatch.setenv(key, value)
        monkeypatch.setenv("GEMINI_MIN_INTERVAL_S", _REAL_INTERVAL)
        monkeypatch.setenv("GEMINI_RETRY_AFTER_429_S", "30")
    else:
        monkeypatch.setattr(socket.socket, "connect", _guarded_connect)
        monkeypatch.setattr(socket.socket, "connect_ex", _guarded_connect_ex)
        monkeypatch.setattr(socket, "getaddrinfo", _guarded_getaddrinfo)
    yield


def real_llm_key(name: str = "GOOGLE_API_KEY") -> str:
    return _REAL_LLM_KEYS.get(name, "")


# Isolated repo paths


@pytest.fixture
def settings(tmp_path: Path) -> Any:
    """Settings rooted in a temp dir with the real scenarios copied in."""
    import shutil

    from caller.config import load_settings

    shutil.copytree(REPO_ROOT / "scenarios", tmp_path / "scenarios")
    (tmp_path / "src").mkdir()
    shutil.copytree(REPO_ROOT / "src" / "caller", tmp_path / "src" / "caller")
    (tmp_path / "docs").mkdir()
    return load_settings(root=tmp_path)


# Gemini fakes


def genai_response(item: Any) -> Any:
    """A real google.genai response from a script item.

    BaseModel -> its JSON as text; str -> text; (text, [(tool, args), ...]) -> text plus
    function calls.
    """
    from google.genai import types
    from pydantic import BaseModel

    if isinstance(item, types.GenerateContentResponse):
        return item
    if isinstance(item, BaseModel):
        parts = [types.Part(text=item.model_dump_json())]
    elif isinstance(item, str):
        parts = [types.Part(text=item)]
    else:
        text, calls = item
        parts = [types.Part(text=text)] if text else []
        parts += [
            types.Part(function_call=types.FunctionCall(id=f"call_{i}", name=name, args=args))
            for i, (name, args) in enumerate(calls)
        ]
    return types.GenerateContentResponse(
        candidates=[types.Candidate(content=types.Content(role="model", parts=parts))]
    )


class FakeGenaiSDK:
    """Stands in for google.genai.Client: .models.generate_content pops a scripted reply."""

    def __init__(self, script: list[Any]) -> None:
        self.script = list(script)
        self.calls: list[dict[str, Any]] = []
        self.models = self

    def generate_content(self, *, model: str, contents: Any, config: Any) -> Any:
        self.calls.append({"model": model, "contents": contents, "config": config})
        item = self.script.pop(0)
        if isinstance(item, BaseException):
            raise item
        return genai_response(item)


def fake_gemini(script: list[Any], **kw: Any) -> tuple[Any, FakeGenaiSDK]:
    from caller.gemini import GeminiClient

    sdk = FakeGenaiSDK(script)
    kw.setdefault("min_interval_s", 0.0)
    kw.setdefault("retry_after_429_s", 0.0)
    return GeminiClient("dummy", sdk=sdk, **kw), sdk


def rate_limit_error(quota_id: str = "GenerateRequestsPerMinutePerProjectPerModel-FreeTier") -> Any:
    """A 429 shaped like the real one, with a QuotaFailure naming the quota."""
    from google.genai import errors

    return errors.ClientError(
        429,
        {
            "error": {
                "code": 429,
                "message": "quota exceeded",
                "status": "RESOURCE_EXHAUSTED",
                "details": [
                    {
                        "@type": "type.googleapis.com/google.rpc.QuotaFailure",
                        "violations": [{"quotaId": quota_id, "quotaValue": "20"}],
                    }
                ],
            }
        },
    )


def daily_limit_error() -> Any:
    return rate_limit_error("GenerateRequestsPerDayPerProjectPerModel-FreeTier")
