"""Transcript writer and renderer, metrics math, NN numbering."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from caller.metrics import (
    CallMetrics,
    compute_metrics,
    dead_air,
    intervals,
    metrics_markdown,
    percentile,
    reply_latencies,
)
from caller.transcript import (
    CallResult,
    TranscriptLine,
    artifact_base,
    fmt_ts,
    read_jsonl,
    render_markdown,
    speaker_for_role,
    write_jsonl,
)

pytestmark = pytest.mark.unit


def _result(**kw: Any) -> CallResult:
    base = dict(
        call_number=3,
        run_id="run-x",
        scenario_id="refill_routine",
        room="r",
        base_name="03_refill_routine",
        outcome="completed",
        end_reason="goal confirmed",
        started_at=1_700_000_000.0,
        answered_at=1_700_000_002.0,
        ended_at=1_700_000_100.0,
        duration_s=98.0,
    )
    base.update(kw)
    return CallResult(**base)


# Transcript


def test_labels_and_timestamps() -> None:
    assert speaker_for_role("user") == "CLINIC_AGENT"
    assert speaker_for_role("assistant") == "PATIENT_BOT"
    with pytest.raises(ValueError):
        speaker_for_role("system")
    assert fmt_ts(0) == "00:00" and fmt_ts(65.9) == "01:05" and fmt_ts(-3) == "00:00"


def test_jsonl_roundtrip_sorted(tmp_path: Path) -> None:
    lines = [
        TranscriptLine(t=7.2, speaker="PATIENT_BOT", text="Hi, I need a refill.", interrupted=True),
        TranscriptLine(t=0.8, speaker="CLINIC_AGENT", text="Thanks for calling."),
    ]
    path = tmp_path / "03_x.jsonl"
    write_jsonl(lines, path)
    back = read_jsonl(path)
    assert [line.t for line in back] == [0.8, 7.2]
    assert back[1].interrupted is True
    assert set(path.read_text().splitlines()[0].split('"')[1::2]) >= {"t", "speaker", "text"}


def test_markdown_render() -> None:
    lines = [
        TranscriptLine(
            t=12.0, speaker="PATIENT_BOT", text="Lisinopril, ten milligrams.", interrupted=True
        ),
        TranscriptLine(t=3.0, speaker="CLINIC_AGENT", text="How can I help?"),
    ]
    result = _result()
    md = render_markdown(
        result, title="Refill", goal="Get a refill", lines=lines, metrics=None, metrics_md=""
    )
    assert md.startswith("# Call 03: refill_routine")
    assert "- Outcome: completed, the patient bot said goodbye and hung up (goal confirmed)" in md
    assert "- Duration: 01:38" in md
    assert "../recordings/03_refill_routine.mp3" in md
    body = md.split("## Transcript")[1]
    assert body.index("[00:03] CLINIC_AGENT: How can I help?") < body.index("[00:12] PATIENT_BOT")
    assert "Lisinopril, ten milligrams. [cut off]" in body
    assert "observations" not in md.lower()
    assert "user:" not in md.lower() and "assistant:" not in md.lower()


def test_markdown_metrics_block() -> None:
    m = CallMetrics(duration_s=60, outcome="completed", turn_count=4, clinic_turns=2, bot_turns=2)
    md = render_markdown(
        _result(), title="", goal="g", lines=[], metrics=m, metrics_md=metrics_markdown(m)
    )
    assert "## Metrics" in md and "Reply latency p50 / p95: n/a" in md
    assert "(no speech captured)" in md


# Metrics


def _ev(t: float, kind: str, **kw: Any) -> dict[str, Any]:
    return {"t": t, "kind": kind, **kw}


TIMELINE = [
    _ev(0.0, "clinic_speech_start"),
    _ev(2.0, "clinic_speech_end"),
    _ev(3.0, "bot_speech_start"),  # reply after 1.0 s
    _ev(5.0, "bot_speech_end"),
    _ev(6.0, "clinic_speech_start"),
    _ev(8.0, "clinic_speech_end"),
    _ev(8.5, "bot_speech_start"),  # reply after 0.5 s
    _ev(10.0, "bot_speech_end"),
    _ev(10.5, "clinic_speech_start"),
    _ev(11.5, "bot_speech_start"),  # bot talks over clinic: interruption, overlap 0.5 s
    _ev(12.0, "clinic_speech_end"),
    _ev(13.0, "bot_speech_end"),
    _ev(13.0, "bot_interrupted"),
    _ev(17.0, "clinic_speech_start"),  # 4 s dead air before this
    _ev(18.0, "clinic_speech_end"),
    _ev(1.0, "llm_ttft", value=0.4),
    _ev(2.0, "llm_ttft", value=0.6),
    _ev(3.0, "tts_ttfb", value=0.2),
]


def test_percentiles() -> None:
    assert percentile([], 50) is None
    assert percentile([2.0], 95) == 2.0
    assert percentile([1.0, 0.5], 50) == 0.75
    assert percentile([0.5, 1.0], 95) == 0.975
    assert percentile([1, 2, 3, 4, 5], 50) == 3


def test_intervals_pair_and_close_open_ones() -> None:
    evs = [
        _ev(1, "clinic_speech_start"),
        _ev(2, "clinic_speech_end"),
        _ev(5, "clinic_speech_start"),
    ]
    assert intervals(evs, "clinic_speech_start", "clinic_speech_end", 9.0) == [(1, 2), (5, 9.0)]


def test_full_timeline_metrics() -> None:
    m = compute_metrics(TIMELINE, clinic_turns=4, bot_turns=3, duration_s=20.0, outcome="completed")
    assert m.reply_latency_samples == 2
    assert m.reply_latency_p50_s == 0.75
    assert m.reply_latency_p95_s == 0.975
    assert m.overlap_events == 1 and m.overlap_total_s == 0.5
    assert m.interruptions_by_bot == 1
    assert m.interruptions_by_clinic == 1
    assert [(g.start_s, g.duration_s) for g in m.dead_air_gaps] == [(13.0, 4.0)]
    assert m.llm_ttft_p50_s == 0.5 and m.tts_ttfb_p50_s == 0.2
    assert m.turn_count == 7 and m.duration_s == 20.0 and m.outcome == "completed"


def test_probe_turns_excluded_from_latency() -> None:
    clinic = [(0.0, 2.0)]
    bot = [(9.0, 10.0)]
    assert reply_latencies(clinic, bot, probe_times=[]) == [7.0]
    assert reply_latencies(clinic, bot, probe_times=[8.0]) == []


def test_dead_air_threshold_and_probe_flag() -> None:
    speech = [(0.0, 1.0), (3.9, 5.0), (9.5, 10.0)]
    gaps = dead_air(speech, probe_times=[5.5])
    assert [(g.start_s, g.duration_s, g.during_probe) for g in gaps] == [(5.0, 4.5, True)]


# NN numbering


def test_artifact_base_is_shared(tmp_path: Path, settings: Any) -> None:
    from caller.judge import resolve_calls
    from caller.sms import capture_path

    base = artifact_base(7, "book_routine")
    assert base == "07_book_routine"
    assert artifact_base(12, "x") == "12_x"
    assert capture_path(settings, base).name == "07_book_routine.json"
    (settings.paths.transcripts / f"{base}.call.json").write_text("{}")
    (settings.paths.transcripts / "08_reschedule.call.json").write_text("{}")
    assert resolve_calls(settings, "7") == [base]
    assert resolve_calls(settings, "all") == [base, "08_reschedule"]


def test_outcome_table_and_ended_by() -> None:
    from caller.transcript import OUTCOMES, describe_outcome, ended_by

    assert ended_by("clinic_hangup") == "clinic" and ended_by("dropped") == "clinic"
    assert ended_by("completed") == "bot" and ended_by("timeout") == "system"
    assert "hung up after a real exchange" in describe_outcome("clinic_hangup")
    assert {"completed", "clinic_hangup", "dropped", "timeout", "hold_timeout"} <= set(OUTCOMES)
    m = compute_metrics([], clinic_turns=2, bot_turns=2, duration_s=30, outcome="clinic_hangup")
    assert m.ended_by == "clinic" and "ended by: clinic" in metrics_markdown(m)


def test_judge_prompt_explains_outcomes() -> None:
    from caller.judge import JUDGE_SYSTEM

    assert "clinic_hangup" in JUDGE_SYSTEM and "dropped" in JUDGE_SYSTEM
