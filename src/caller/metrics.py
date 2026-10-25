"""Per-call turn-taking and latency metrics.

Pure functions over the event log the call controller records, so they are easy to test
and can be recomputed offline from runs/calls/<NN>_<scenario>/events.json.

Event kinds used: clinic_speech_start/end, bot_speech_start/end, bot_interrupted,
llm_ttft, tts_ttfb, eou_delay and probe_* markers. Every event has "t" in seconds since answer.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Iterable, Sequence
from typing import Any

from pydantic import BaseModel, Field

from caller.transcript import ended_by

Interval = tuple[float, float]

DEAD_AIR_THRESHOLD_S = 3.0
MIN_OVERLAP_S = 0.2
MAX_REPLY_GAP_S = 20.0
# Bot speech starting within this window after a probe is scripted, not a natural reply.
PROBE_EXCLUSION_S = 3.0
# clinic_speech_end comes from UserStateChangedEvent.created_at, which LiveKit already backdates
# to the real end of speech (VAD silence and inference time removed). So no
# extra offset is applied here.


class DeadAirGap(BaseModel):
    start_s: float
    duration_s: float
    during_probe: bool = False


class CallMetrics(BaseModel):
    duration_s: float
    outcome: str
    ended_by: str = Field("system", description="bot, clinic or system, derived from outcome")
    turn_count: int
    clinic_turns: int
    bot_turns: int
    reply_latency_p50_s: float | None = None
    reply_latency_p95_s: float | None = None
    reply_latency_samples: int = 0
    overlap_events: int = 0
    overlap_total_s: float = 0.0
    interruptions_by_clinic: int = Field(0, description="Bot speech cut off by the clinic agent")
    interruptions_by_bot: int = Field(0, description="Bot started talking over the clinic agent")
    dead_air_gaps: list[DeadAirGap] = Field(default_factory=list)
    llm_ttft_p50_s: float | None = None
    tts_ttfb_p50_s: float | None = None
    eou_delay_p50_s: float | None = None


def percentile(values: Sequence[float], pct: float) -> float | None:
    """Linear-interpolated percentile. None for an empty list."""
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(ordered[0], 3)
    rank = (len(ordered) - 1) * pct / 100.0
    lo, hi = math.floor(rank), math.ceil(rank)
    value = ordered[lo] + (ordered[hi] - ordered[lo]) * (rank - lo)
    return round(value, 3)


def intervals(
    events: Iterable[dict[str, Any]], start_kind: str, end_kind: str, call_end: float
) -> list[Interval]:
    """Pair start/end events into intervals. An unclosed start runs to call_end."""
    out: list[Interval] = []
    open_at: float | None = None
    for ev in sorted(events, key=lambda e: e["t"]):
        if ev["kind"] == start_kind and open_at is None:
            open_at = ev["t"]
        elif ev["kind"] == end_kind and open_at is not None:
            out.append((open_at, max(open_at, ev["t"])))
            open_at = None
    if open_at is not None:
        out.append((open_at, max(open_at, call_end)))
    return out


def _values(events: Iterable[dict[str, Any]], kind: str) -> list[float]:
    return [float(e["value"]) for e in events if e["kind"] == kind and "value" in e]


def _probe_times(events: Iterable[dict[str, Any]]) -> list[float]:
    return [e["t"] for e in events if str(e["kind"]).startswith("probe_")]


def reply_latencies(
    clinic: list[Interval], bot: list[Interval], probe_times: list[float]
) -> list[float]:
    """Clinic end of speech to bot first audio, for each bot turn that is a real reply."""
    latencies: list[float] = []
    for b_start, _ in bot:
        if any(0 <= b_start - p <= PROBE_EXCLUSION_S for p in probe_times):
            continue
        if any(c0 < b_start < c1 for c0, c1 in clinic):
            continue  # talked over the clinic: an interruption, not a reply
        ends = [c1 for _, c1 in clinic if c1 <= b_start]
        if not ends:
            continue
        gap = b_start - max(ends)
        if 0 <= gap <= MAX_REPLY_GAP_S:
            latencies.append(round(gap, 3))
    return latencies


def overlaps(clinic: list[Interval], bot: list[Interval]) -> list[float]:
    out: list[float] = []
    for c0, c1 in clinic:
        for b0, b1 in bot:
            dur = min(c1, b1) - max(c0, b0)
            if dur >= MIN_OVERLAP_S:
                out.append(round(dur, 3))
    return out


def bot_interruptions(clinic: list[Interval], bot: list[Interval]) -> int:
    return sum(
        1 for b0, _ in bot if any(c0 + MIN_OVERLAP_S < b0 < c1 - MIN_OVERLAP_S for c0, c1 in clinic)
    )


def dead_air(
    speech: list[Interval], probe_times: list[float], threshold: float = DEAD_AIR_THRESHOLD_S
) -> list[DeadAirGap]:
    """Gaps longer than `threshold` where neither side was speaking."""
    if not speech:
        return []
    merged: list[list[float]] = []
    for s, e in sorted(speech):
        if merged and s <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    gaps: list[DeadAirGap] = []
    for (_, prev_end), (next_start, _) in itertools.pairwise(merged):
        duration = next_start - prev_end
        if duration > threshold:
            during_probe = any(prev_end - 1.0 <= p <= next_start for p in probe_times)
            gaps.append(
                DeadAirGap(
                    start_s=round(prev_end, 2),
                    duration_s=round(duration, 2),
                    during_probe=during_probe,
                )
            )
    return gaps


def compute_metrics(
    events: list[dict[str, Any]],
    *,
    clinic_turns: int,
    bot_turns: int,
    duration_s: float,
    outcome: str,
) -> CallMetrics:
    clinic = intervals(events, "clinic_speech_start", "clinic_speech_end", duration_s)
    bot = intervals(events, "bot_speech_start", "bot_speech_end", duration_s)
    probes = _probe_times(events)
    latencies = reply_latencies(clinic, bot, probes)
    overlap_durations = overlaps(clinic, bot)
    return CallMetrics(
        duration_s=round(duration_s, 2),
        outcome=outcome,
        ended_by=ended_by(outcome),
        turn_count=clinic_turns + bot_turns,
        clinic_turns=clinic_turns,
        bot_turns=bot_turns,
        reply_latency_p50_s=percentile(latencies, 50),
        reply_latency_p95_s=percentile(latencies, 95),
        reply_latency_samples=len(latencies),
        overlap_events=len(overlap_durations),
        overlap_total_s=round(sum(overlap_durations), 2),
        interruptions_by_clinic=sum(1 for e in events if e["kind"] == "bot_interrupted"),
        interruptions_by_bot=bot_interruptions(clinic, bot),
        dead_air_gaps=dead_air(clinic + bot, probes),
        llm_ttft_p50_s=percentile(_values(events, "llm_ttft"), 50),
        tts_ttfb_p50_s=percentile(_values(events, "tts_ttfb"), 50),
        eou_delay_p50_s=percentile(_values(events, "eou_delay"), 50),
    )


def _fmt_s(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.2f} s"


def metrics_markdown(m: CallMetrics) -> str:
    """Short metrics block for the transcript header."""
    natural_gaps = [g for g in m.dead_air_gaps if not g.during_probe]
    return "\n".join(
        [
            f"- Reply latency p50 / p95: {_fmt_s(m.reply_latency_p50_s)} / "
            f"{_fmt_s(m.reply_latency_p95_s)} ({m.reply_latency_samples} replies)",
            f"- LLM TTFT p50: {_fmt_s(m.llm_ttft_p50_s)}, TTS first byte p50: "
            f"{_fmt_s(m.tts_ttfb_p50_s)}, end-of-turn delay p50: {_fmt_s(m.eou_delay_p50_s)}",
            f"- Turns: {m.turn_count} (clinic {m.clinic_turns}, bot {m.bot_turns}); "
            f"ended by: {m.ended_by}",
            f"- Overlaps: {m.overlap_events} ({m.overlap_total_s:.1f} s total); interruptions by "
            f"clinic agent: {m.interruptions_by_clinic}, by bot: {m.interruptions_by_bot}",
            f"- Dead air over {DEAD_AIR_THRESHOLD_S:.0f} s: {len(natural_gaps)}"
            + (
                " ("
                + ", ".join(f"{g.duration_s:.1f} s at {g.start_s:.0f} s" for g in natural_gaps)
                + ")"
                if natural_gaps
                else ""
            ),
        ]
    )
