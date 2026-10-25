"""Ledger persistence, caps, audit log and config loading."""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path
from typing import Any

import pytest

from caller.config import REQUIRED_VARS, ConfigError, CostRates, load_settings
from caller.guardrails import CapExceeded, check_caps
from caller.ledger import Ledger, Usage, estimate_cost

pytestmark = pytest.mark.unit


def _ledger(tmp_path: Path) -> Ledger:
    return Ledger(tmp_path / "ledger.json", tmp_path / "audit.jsonl", CostRates())


def _begin(ledger: Ledger, n: int, run: str = "run-a") -> None:
    ledger.begin_call(
        call_number=n,
        run_id=run,
        scenario_id="book_routine",
        room=f"r{n}",
        destination="+18054398008",
    )


def test_ledger_persists_across_instances(tmp_path: Path) -> None:
    led = _ledger(tmp_path)
    _begin(led, 1)
    led.finish_call(
        1, outcome="completed", answered_at=100.0, ended_at=190.0, usage=Usage(connected_s=90)
    )
    again = _ledger(tmp_path)
    entry = again.get(1)
    assert entry is not None
    assert entry.status == "finished" and entry.outcome == "completed"
    assert entry.duration_s == 90.0
    assert again.next_call_number() == 2


def test_in_flight_call_reserves_worst_case(tmp_path: Path) -> None:
    led = _ledger(tmp_path)
    _begin(led, 1)
    assert led.total_spend() == CostRates().worst_case_call_usd


def test_duplicate_call_number_rejected(tmp_path: Path) -> None:
    led = _ledger(tmp_path)
    _begin(led, 1)
    with pytest.raises(ValueError):
        _begin(led, 1)


def test_audit_line_per_finished_call(tmp_path: Path) -> None:
    led = _ledger(tmp_path)
    for n in (1, 2):
        _begin(led, n)
        led.finish_call(n, outcome="timeout", answered_at=0.0, ended_at=210.0, usage=Usage(210))
    lines = [json.loads(x) for x in (tmp_path / "audit.jsonl").read_text().splitlines()]
    assert len(lines) == 2
    assert set(lines[0]) >= {
        "timestamp",
        "scenario",
        "destination",
        "room",
        "duration_s",
        "outcome",
    }
    assert lines[1]["destination"] == "+18054398008" and lines[1]["outcome"] == "timeout"


def test_estimate_cost_rounds_telephony_up() -> None:
    parts = estimate_cost(Usage(connected_s=61), CostRates())
    assert parts["telephony"] == pytest.approx(2 * CostRates().telephony_per_min)
    assert parts["total"] == pytest.approx(
        sum(v for k, v in parts.items() if k != "total"), abs=1e-3
    )
    assert estimate_cost(Usage(), CostRates())["total"] == 0


def test_call_cap_per_run(tmp_path: Path, settings: Any) -> None:
    led = _ledger(tmp_path)
    for n in range(1, 4):
        _begin(led, n)
        led.finish_call(n, outcome="completed", answered_at=0, ended_at=1, usage=Usage(1))
    caps = settings.caps.__class__(
        max_calls_per_run=3, spend_cap_usd=100, max_call_seconds=210, cooldown_seconds=0
    )
    with pytest.raises(CapExceeded, match="MAX_CALLS_PER_RUN"):
        check_caps(led, "run-a", caps, CostRates())
    check_caps(led, "run-b", caps, CostRates())  # cap is per run


def test_spend_cap_counts_next_call_reservation(tmp_path: Path, settings: Any) -> None:
    led = _ledger(tmp_path)
    w = CostRates().worst_case_call_usd
    caps = settings.caps.__class__(
        max_calls_per_run=99, spend_cap_usd=1.5 * w, max_call_seconds=210, cooldown_seconds=0
    )
    check_caps(led, "run-a", caps, CostRates())  # 0 + w <= 1.5 w
    _begin(led, 1)  # reserves w, so the next call would make 2 w
    with pytest.raises(CapExceeded, match="SPEND_CAP_USD"):
        check_caps(led, "run-a", caps, CostRates())


# Config


def test_missing_required_var_fails_fast(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LIVEKIT_SIP_OUTBOUND_TRUNK_ID")
    monkeypatch.delenv("DEEPGRAM_API_KEY")
    with pytest.raises(ConfigError) as err:
        load_settings(require=("call",), root=tmp_path)
    msg = str(err.value)
    assert "LIVEKIT_SIP_OUTBOUND_TRUNK_ID" in msg and "DEEPGRAM_API_KEY" in msg
    assert ".env.example" in msg


def test_dryrun_needs_only_google(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for var in REQUIRED_VARS["call"]:
        if var != "GOOGLE_API_KEY":
            monkeypatch.delenv(var, raising=False)
    load_settings(require=("dryrun",), root=tmp_path)


def test_bad_caller_id_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CALLER_ID_NUMBER", "805-555-0100")
    with pytest.raises(ConfigError, match=r"E.164"):
        load_settings(root=tmp_path)


def test_max_call_seconds_ceiling(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MAX_CALL_SECONDS", "300")
    with pytest.raises(ConfigError):
        load_settings(root=tmp_path)


def test_defaults(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for var in ("MAX_CALLS_PER_RUN", "SPEND_CAP_USD", "MAX_CALL_SECONDS", "COOLDOWN_SECONDS"):
        monkeypatch.delenv(var)
    s = load_settings(root=tmp_path)
    assert (s.caps.max_calls_per_run, s.caps.spend_cap_usd) == (20, 15.0)
    assert (s.caps.max_call_seconds, s.caps.cooldown_seconds) == (210, 25)
    assert s.models.persona_llm == "gemini-2.5-flash"
    assert s.models.persona_llm_fallback == "gemini-3.5-flash-lite"
    assert s.models.persona_thinking_budget == 0
    assert s.models.stt == "flux-general-en" and s.models.stt_fallback == "nova-3"
    assert s.models.tts == "sonic-3" and s.models.judge == "gemini-2.5-flash"
    t = s.turn
    assert t.turn_detection == "stt"
    assert (t.endpointing_min_delay, t.endpointing_max_delay) == (0.0, 3.0)
    assert t.interruption_mode == "adaptive" and t.interruption_min_duration == 0.5
    assert t.resume_false_interruption and t.preemptive_generation
    assert (s.timing.first_speech_wait, s.timing.hello_wait, s.timing.hold_timeout) == (6, 10, 45)
    assert s.paths.ledger == tmp_path / "runs" / "ledger.json"
    assert repr(s.secrets) == "Secrets(<redacted>)"


def test_destination_is_not_a_config_field() -> None:
    import dataclasses

    from caller import config

    for cls in (config.Secrets, config.Dialing, config.Caps, config.Models):
        names = {f.name.lower() for f in dataclasses.fields(cls)}
        assert not any("destination" in n or "call_to" in n for n in names), cls
    env_example = (Path(__file__).resolve().parents[1] / ".env.example").read_text()
    keys = [
        ln.split("=")[0] for ln in env_example.splitlines() if "=" in ln and not ln.startswith("#")
    ]
    assert not any("DEST" in k or "CALL_TO" in k for k in keys)


def test_total_call_cap_across_runs(tmp_path: Path, settings: Any) -> None:
    led = _ledger(tmp_path)
    for n, run in ((1, "run-a"), (2, "run-a"), (3, "run-b")):
        _begin(led, n, run)
        led.finish_call(n, outcome="completed", answered_at=0, ended_at=1, usage=Usage(1))
    assert led.total_call_count() == 3
    caps = settings.caps.__class__(
        max_calls_per_run=99,
        spend_cap_usd=100,
        max_call_seconds=210,
        cooldown_seconds=0,
        max_calls_total=3,
    )
    with pytest.raises(
        CapExceeded, match="MAX_CALLS_TOTAL reached: 3 calls placed across all runs"
    ):
        check_caps(led, "run-new", caps, CostRates())  # a brand new run is still capped
    roomy = dataclasses.replace(caps, max_calls_total=4)
    check_caps(led, "run-new", roomy, CostRates())


def test_max_calls_total_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MAX_CALLS_TOTAL")
    assert load_settings(root=tmp_path).caps.max_calls_total == 26
    monkeypatch.setenv("MAX_CALLS_TOTAL", "5")
    assert load_settings(root=tmp_path).caps.max_calls_total == 5
    monkeypatch.setenv("MAX_CALLS_TOTAL", "0")
    with pytest.raises(ConfigError, match="MAX_CALLS_TOTAL"):
        load_settings(root=tmp_path)
    example = (Path(__file__).resolve().parents[1] / ".env.example").read_text()
    assert "MAX_CALLS_TOTAL=26" in example


def test_every_command_needs_only_google_for_llms() -> None:
    for group in ("call", "judge", "dryrun"):
        assert "GOOGLE_API_KEY" in REQUIRED_VARS[group]
        assert not any("OPENAI" in v or "ANTHROPIC" in v for v in REQUIRED_VARS[group])


def test_gemini_pacing_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_MIN_INTERVAL_S")
    monkeypatch.delenv("GEMINI_RETRY_AFTER_429_S")
    s = load_settings(root=tmp_path)
    assert s.gemini.min_request_interval_s == 12.0 and s.gemini.retry_after_429_s == 30.0
    assert (
        s.models.judge == "gemini-2.5-flash" and s.models.dryrun_clinic == "gemini-3.5-flash-lite"
    )


def test_preemptive_generation_flag(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from caller.agent import build_turn_handling

    monkeypatch.delenv("PREEMPTIVE_GENERATION", raising=False)
    on = load_settings(root=tmp_path)
    assert on.turn.preemptive_generation is True
    assert build_turn_handling(on)["preemptive_generation"] == {"enabled": True}
    monkeypatch.setenv("PREEMPTIVE_GENERATION", "0")
    off = load_settings(root=tmp_path)
    assert build_turn_handling(off)["preemptive_generation"] == {"enabled": False}
    assert off.turn.endpointing_max_delay == 3.0  # other turn values keep their defaults
    monkeypatch.setenv("PREEMPTIVE_GENERATION", "sometimes")
    with pytest.raises(ConfigError, match="PREEMPTIVE_GENERATION"):
        load_settings(root=tmp_path)
    assert (
        "PREEMPTIVE_GENERATION=1"
        in (Path(__file__).resolve().parents[1] / ".env.example").read_text()
    )


def test_cartesia_usage_tracked_per_call_and_reported(tmp_path: Path) -> None:
    led = _ledger(tmp_path)
    _begin(led, 1)
    led.finish_call(
        1,
        outcome="completed",
        answered_at=0,
        ended_at=120,
        usage=Usage(120, cartesia_characters=1500, cartesia_seconds=98.4),
    )
    _begin(led, 2)
    # No audio duration reported: seconds estimated from characters at 15 chars/s.
    led.finish_call(
        2, outcome="completed", answered_at=0, ended_at=60, usage=Usage(60, cartesia_characters=900)
    )
    assert led.get(1).cartesia_seconds == 98.4  # type: ignore[union-attr]
    assert led.get(2).cartesia_seconds == 60.0  # type: ignore[union-attr]
    assert led.cartesia_usage() == (2400, 158.4)
    summary = led.summary()
    assert "Cartesia: 2400 of 20000 free credits used (~158 s of audio), 17600 left" in summary
    assert "WARNING" not in summary
    assert "   1500   98.4" in summary


def test_cartesia_low_credit_warning(tmp_path: Path) -> None:
    led = _ledger(tmp_path)
    for n in range(1, 4):
        _begin(led, n)
        led.finish_call(
            n,
            outcome="completed",
            answered_at=0,
            ended_at=60,
            usage=Usage(60, cartesia_characters=5800),
        )
    report = led.cartesia_report()
    assert "17400 of 20000" in report and "2600 left" in report
    assert "WARNING: under 3000 Cartesia credits left (about 5800 per call so far)" in report
