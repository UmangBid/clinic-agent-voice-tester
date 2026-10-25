"""Typed settings loaded from .env.

Everything tunable lives here so a model swap or a turn-handling tweak is a one-line change.
The destination number is deliberately absent: it is a constant in guardrails.py.
"""

from __future__ import annotations

import os
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[2]

# Which env vars each kind of command needs. Commands only fail on what they actually use.
REQUIRED_VARS: dict[str, tuple[str, ...]] = {
    "call": (
        "LIVEKIT_URL",
        "LIVEKIT_API_KEY",
        "LIVEKIT_API_SECRET",
        "LIVEKIT_SIP_OUTBOUND_TRUNK_ID",
        "CALLER_ID_NUMBER",
        "DEEPGRAM_API_KEY",
        "GOOGLE_API_KEY",
        "CARTESIA_API_KEY",
    ),
    "sms": ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "CALLER_ID_NUMBER"),
    "judge": ("GOOGLE_API_KEY",),
    "dryrun": ("GOOGLE_API_KEY",),
}

_E164 = re.compile(r"^\+[1-9][0-9]{7,14}$")


class ConfigError(RuntimeError):
    """Raised when required configuration is missing or malformed."""


@dataclass(frozen=True)
class Models:
    """Model names. Swapping a provider model is a one-line change here."""

    # Gemini rate limits are per model, so the fallback is a different model.
    persona_llm: str = "gemini-2.5-flash"
    persona_llm_fallback: str = "gemini-3.5-flash-lite"
    # 0 turns thinking off: a spoken reply needs low time to first token, not reasoning.
    # Gemini 3.x models take a level instead; gemini.thinking_config_for maps 0 to "minimal".
    # gemini-2.5-flash-lite returns 404 for new API keys, hence a 3.5 Flash-Lite fallback.
    persona_thinking_budget: int = 0
    persona_temperature: float = 0.7
    persona_max_tokens: int = 120
    # The Google plugin sends the FallbackAdapter's 5 s attempt timeout as the Gemini server
    # deadline, and the API rejects anything under 10 s with a 400.
    persona_gemini_deadline_ms: int = 10_000
    stt: str = "flux-general-en"
    stt_fallback: str = "nova-3"
    tts: str = "sonic-3"
    tts_fallback_default_voice: str = "aura-2-thalia-en"
    judge: str = "gemini-2.5-flash"
    # The fake front desk runs on its own model so it draws on a separate per-model quota.
    dryrun_clinic: str = "gemini-3.5-flash-lite"
    # Backup only, used when OPENAI_API_KEY is set and Gemini fails. The persona backup is
    # gpt-4.1-mini because gpt-5.6-luna on Chat Completions never called end_call in testing;
    # it stays the judge backup, sent with reasoning effort "none".
    openai_persona: str = "gpt-4.1-mini"
    openai_judge: str = "gpt-5.6-luna"


@dataclass(frozen=True)
class TurnHandling:
    """Starting turn-handling values. Names map onto LiveKit TurnHandlingOptions keys."""

    turn_detection: str = "stt"
    endpointing_min_delay: float = 0.0
    endpointing_max_delay: float = 3.0
    interruption_mode: str = "adaptive"
    interruption_min_duration: float = 0.5
    resume_false_interruption: bool = True
    false_interruption_timeout: float = 2.0
    # Starts the LLM before end of turn is confirmed. Faster replies, but every discarded
    # guess is an extra LLM request. Set PREEMPTIVE_GENERATION=0 if calls hit 429s.
    preemptive_generation: bool = True
    # Flux end-of-turn knobs. None keeps the Deepgram defaults.
    flux_eot_threshold: float | None = None
    flux_eager_eot_threshold: float | None = None
    flux_eot_timeout_ms: int | None = None


@dataclass(frozen=True)
class GeminiQuota:
    """Pacing for batch commands (judge, calibration, dry run). Per model."""

    # Safe for low per-minute limits on new keys. Lower it on a higher tier.
    min_request_interval_s: float = 12.0
    retry_after_429_s: float = 30.0


@dataclass(frozen=True)
class CallTiming:
    """Timers the call controller uses. All in seconds."""

    first_speech_wait: float = 6.0
    hello_wait: float = 10.0
    hold_timeout: float = 45.0
    end_warning: float = 20.0
    barge_in_after: float = 2.5
    long_silence_min: float = 8.0
    long_silence_max: float = 10.0
    long_silence_after_turn: int = 3
    max_duration_ceiling: int = 240
    history_turns: int = 12
    result_wait_margin: float = 90.0


@dataclass(frozen=True)
class Caps:
    max_calls_per_run: int
    spend_cap_usd: float
    max_call_seconds: int
    cooldown_seconds: int
    # Lifetime cap across every run in runs/ledger.json, so reruns cannot quietly add up.
    max_calls_total: int = 26


@dataclass(frozen=True)
class CostRates:
    """Rough per-unit prices for spend estimates. Conservative on purpose."""

    # Real money: Twilio SIP minutes. Deepgram draws down its signup credit, tracked in dollars.
    telephony_per_min: float = 0.014
    stt_per_min: float = 0.0077
    # Not counted per call: Cartesia credits are tracked separately (cartesia_* below).
    # Set the LLM rates to include Gemini spend in the ledger.
    tts_per_1k_chars: float = 0.0
    persona_llm_input_per_1m: float = 0.0
    persona_llm_output_per_1m: float = 0.0
    judge_per_call: float = 0.0
    # Reserved before each call so one call cannot blow through the cap: 4 min of telephony
    # (billed per started minute, ceiling 240 s) plus STT, rounded up.
    worst_case_call_usd: float = 0.15
    # Cartesia free plan: 20000 credits, one credit per character synthesized with Sonic.
    cartesia_free_credits: int = 20000
    cartesia_warn_below: int = 3000
    # Only used when a call reports no audio duration: typical conversational pace.
    cartesia_chars_per_second: float = 15.0


@dataclass(frozen=True)
class Dialing:
    agent_name: str = "clinic-test-patient"
    krisp_enabled: bool = True
    ringing_timeout_s: int = 40
    setup_retries: int = 2
    backoff_base_s: float = 2.0
    participant_identity: str = "clinic-agent"


@dataclass(frozen=True)
class SmsPolling:
    window_after_call_s: int = 300
    poll_interval_s: int = 30
    lookback_before_call_s: int = 30


@dataclass(frozen=True)
class Paths:
    root: Path

    @property
    def runs(self) -> Path:
        return self.root / "runs"

    @property
    def calls(self) -> Path:
        return self.runs / "calls"

    @property
    def dryrun(self) -> Path:
        return self.runs / "dryrun"

    @property
    def ledger(self) -> Path:
        return self.runs / "ledger.json"

    @property
    def audit(self) -> Path:
        return self.runs / "audit.jsonl"

    @property
    def dial_lock(self) -> Path:
        return self.runs / ".dial.lock"

    @property
    def stop_file(self) -> Path:
        return self.root / "STOP"

    @property
    def scenarios(self) -> Path:
        return self.root / "scenarios"

    @property
    def src(self) -> Path:
        return self.root / "src"

    @property
    def artifacts(self) -> Path:
        return self.root / "artifacts"

    @property
    def recordings(self) -> Path:
        return self.artifacts / "recordings"

    @property
    def transcripts(self) -> Path:
        return self.artifacts / "transcripts"

    @property
    def sms(self) -> Path:
        return self.artifacts / "sms"

    @property
    def findings(self) -> Path:
        return self.artifacts / "findings"

    @property
    def recon(self) -> Path:
        return self.root / "docs" / "RECON.md"

    def ensure(self) -> None:
        for p in (
            self.runs,
            self.calls,
            self.dryrun,
            self.recordings,
            self.transcripts,
            self.sms,
            self.findings,
        ):
            p.mkdir(parents=True, exist_ok=True)


@dataclass(frozen=True)
class Secrets:
    livekit_url: str
    livekit_api_key: str
    livekit_api_secret: str
    sip_outbound_trunk_id: str
    caller_id_number: str
    deepgram_api_key: str
    google_api_key: str
    cartesia_api_key: str
    twilio_account_sid: str
    twilio_auth_token: str
    # Optional: enables OpenAI as the last fallback after Gemini, live and in batch commands.
    openai_api_key: str = ""

    def __repr__(self) -> str:
        return "Secrets(<redacted>)"


@dataclass(frozen=True)
class Settings:
    secrets: Secrets
    caps: Caps
    paths: Paths
    models: Models = field(default_factory=Models)
    turn: TurnHandling = field(default_factory=TurnHandling)
    timing: CallTiming = field(default_factory=CallTiming)
    costs: CostRates = field(default_factory=CostRates)
    dialing: Dialing = field(default_factory=Dialing)
    sms: SmsPolling = field(default_factory=SmsPolling)
    gemini: GeminiQuota = field(default_factory=GeminiQuota)
    # Words removed from every transcript and report (REDACT_TERMS in .env, comma separated).
    redact_terms: tuple[str, ...] = ()


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


def _int_env(name: str, default: int) -> int:
    raw = _env(name)
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be an integer, got {raw!r}") from exc


def _float_env(name: str, default: float) -> float:
    raw = _env(name)
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be a number, got {raw!r}") from exc


def _bool_env(name: str, default: bool) -> bool:
    raw = _env(name).lower()
    if not raw:
        return default
    if raw in ("1", "true", "yes", "on"):
        return True
    if raw in ("0", "false", "no", "off"):
        return False
    raise ConfigError(f"{name} must be 1 or 0, got {raw!r}")


def _check_required(require: Iterable[str]) -> None:
    missing: list[str] = []
    for group in require:
        if group not in REQUIRED_VARS:
            raise ConfigError(f"Unknown requirement group {group!r}")
        missing.extend(v for v in REQUIRED_VARS[group] if not _env(v) and v not in missing)
    if missing:
        raise ConfigError(
            "Missing required environment variables: "
            + ", ".join(missing)
            + ". Copy .env.example to .env and fill them in."
        )


def _load_caps(ceiling: int) -> Caps:
    caps = Caps(
        max_calls_per_run=_int_env("MAX_CALLS_PER_RUN", 20),
        spend_cap_usd=_float_env("SPEND_CAP_USD", 15.0),
        max_call_seconds=_int_env("MAX_CALL_SECONDS", 210),
        cooldown_seconds=_int_env("COOLDOWN_SECONDS", 25),
        max_calls_total=_int_env("MAX_CALLS_TOTAL", 26),
    )
    if not 30 <= caps.max_call_seconds <= ceiling:
        raise ConfigError(f"MAX_CALL_SECONDS must be between 30 and {ceiling}")
    if caps.max_calls_total < 1:
        raise ConfigError("MAX_CALLS_TOTAL must be at least 1")
    if caps.max_calls_per_run < 1 or caps.spend_cap_usd <= 0 or caps.cooldown_seconds < 0:
        raise ConfigError("MAX_CALLS_PER_RUN, SPEND_CAP_USD and COOLDOWN_SECONDS must be positive")
    return caps


def load_settings(require: Iterable[str] = (), root: Path = REPO_ROOT) -> Settings:
    """Load .env and build Settings. Fails fast with a clear message on missing vars."""
    load_dotenv(root / ".env", override=False)
    _check_required(require)

    caller_id = _env("CALLER_ID_NUMBER")
    if caller_id and not _E164.match(caller_id):
        raise ConfigError(f"CALLER_ID_NUMBER must be E.164 like +18055550100, got {caller_id!r}")

    secrets = Secrets(
        livekit_url=_env("LIVEKIT_URL"),
        livekit_api_key=_env("LIVEKIT_API_KEY"),
        livekit_api_secret=_env("LIVEKIT_API_SECRET"),
        sip_outbound_trunk_id=_env("LIVEKIT_SIP_OUTBOUND_TRUNK_ID"),
        caller_id_number=caller_id,
        deepgram_api_key=_env("DEEPGRAM_API_KEY"),
        google_api_key=_env("GOOGLE_API_KEY"),
        cartesia_api_key=_env("CARTESIA_API_KEY"),
        twilio_account_sid=_env("TWILIO_ACCOUNT_SID"),
        twilio_auth_token=_env("TWILIO_AUTH_TOKEN"),
        openai_api_key=_env("OPENAI_API_KEY"),
    )
    timing = CallTiming()
    paths = Paths(root=root)
    paths.ensure()
    gemini = GeminiQuota(
        min_request_interval_s=_float_env("GEMINI_MIN_INTERVAL_S", 12.0),
        retry_after_429_s=_float_env("GEMINI_RETRY_AFTER_429_S", 30.0),
    )
    turn = TurnHandling(preemptive_generation=_bool_env("PREEMPTIVE_GENERATION", True))
    return Settings(
        secrets=secrets,
        caps=_load_caps(timing.max_duration_ceiling),
        paths=paths,
        timing=timing,
        gemini=gemini,
        turn=turn,
        redact_terms=tuple(t.strip() for t in _env("REDACT_TERMS").split(",") if t.strip()),
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Cached settings for the worker process, which needs the full call configuration."""
    return load_settings(require=("call",))
