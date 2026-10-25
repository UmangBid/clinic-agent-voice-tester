"""Call transcript and call record models.

LiveKit calls the remote side "user" and our side "agent". In this project the remote side
is the clinic agent and our side is the patient bot, so everything is relabeled here.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, Field

if TYPE_CHECKING:
    from caller.metrics import CallMetrics

Speaker = Literal["CLINIC_AGENT", "PATIENT_BOT"]

_ROLE_TO_SPEAKER: dict[str, Speaker] = {"user": "CLINIC_AGENT", "assistant": "PATIENT_BOT"}


def speaker_for_role(role: str) -> Speaker:
    """Map a LiveKit chat role to our speaker label."""
    try:
        return _ROLE_TO_SPEAKER[role]
    except KeyError as exc:
        raise ValueError(f"no speaker for role {role!r}") from exc


def artifact_base(call_number: int, scenario_id: str) -> str:
    """Shared NN_<scenario> stem for every artifact of one call."""
    return f"{call_number:02d}_{scenario_id}"


# How each call outcome reads in transcripts and judge input, and which side ended the call.
OUTCOMES: dict[str, tuple[str, str]] = {
    "completed": ("bot", "the patient bot said goodbye and hung up"),
    "clinic_hangup": ("clinic", "the clinic agent hung up after a real exchange"),
    "dropped": ("clinic", "the clinic side disconnected mid-call or before any exchange"),
    "timeout": ("system", "the call hit its time limit"),
    "max_turns": ("system", "the call hit its turn limit"),
    "no_answer_audio": ("system", "the clinic agent never spoke after answering"),
    "hold_timeout": ("system", "continuous hold audio, so the bot hung up"),
    "setup_failed": ("system", "the call could not be set up"),
    "aborted": ("system", "the operator pressed Ctrl-C"),
    "refused": ("system", "a guardrail refused the call before dialing"),
    "error": ("system", "the call ended on an unexpected error"),
}


def ended_by(outcome: str) -> str:
    return OUTCOMES.get(outcome, ("system", ""))[0]


def describe_outcome(outcome: str) -> str:
    return OUTCOMES.get(outcome, ("system", outcome))[1]


class TranscriptLine(BaseModel):
    t: float = Field(description="Seconds since the call was answered")
    speaker: Speaker
    text: str
    interrupted: bool = False


class FilterEvent(BaseModel):
    t: float
    rule: str
    snippet: str
    action: Literal["regenerated", "dropped"]


class CallResult(BaseModel):
    """Everything the CLI, judge and ledger need to know about one finished call."""

    call_number: int
    run_id: str
    scenario_id: str
    room: str
    base_name: str
    pilot: bool = False
    outcome: str
    end_reason: str = ""
    goal_status: str = "not_started"
    started_at: float
    answered_at: float | None = None
    ended_at: float
    duration_s: float = 0.0
    turns: int = 0
    dial_attempts: int = 0
    filter_events: list[FilterEvent] = Field(default_factory=list)
    probes_fired: list[str] = Field(default_factory=list)
    error: str | None = None


# JSONL (source of truth)


def write_jsonl(lines: list[TranscriptLine], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    ordered = sorted(lines, key=lambda line: line.t)
    with path.open("w", encoding="utf-8") as fh:
        for line in ordered:
            fh.write(line.model_dump_json() + "\n")


def read_jsonl(path: Path) -> list[TranscriptLine]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as fh:
        return [TranscriptLine.model_validate_json(row) for row in fh if row.strip()]


def read_call_result(path: Path) -> CallResult | None:
    if not path.exists():
        return None
    return CallResult.model_validate(json.loads(path.read_text(encoding="utf-8")))


# Markdown


def fmt_ts(seconds: float) -> str:
    """Seconds since answer as mm:ss."""
    total = max(0, int(seconds))
    return f"{total // 60:02d}:{total % 60:02d}"


def render_line(line: TranscriptLine) -> str:
    suffix = " [cut off]" if line.interrupted else ""
    return f"[{fmt_ts(line.t)}] {line.speaker}: {line.text}{suffix}"


def render_markdown(
    result: CallResult,
    *,
    title: str,
    goal: str,
    lines: list[TranscriptLine],
    metrics: CallMetrics | None,
    metrics_md: str = "",
    audio: str | None = None,
) -> str:
    started = datetime.fromtimestamp(result.started_at, tz=UTC).strftime("%Y-%m-%d %H:%M UTC")
    outcome = f"{result.outcome}, {describe_outcome(result.outcome)}"
    outcome += f" ({result.end_reason})" if result.end_reason else ""
    if audio is None:
        audio = f"../recordings/{result.base_name}.mp3 (left: clinic agent, right: patient bot)"
    out = [
        f"# Call {result.call_number:02d}: {result.scenario_id}",
        "",
        f"- Scenario: {result.scenario_id}" + (f", {title}" if title else ""),
        f"- Goal: {goal}",
        f"- Date: {started}",
        f"- Duration: {fmt_ts(result.duration_s)}",
        f"- Outcome: {outcome}",
        f"- Bot goal status at end: {result.goal_status}",
        f"- Audio: {audio}",
    ]
    if metrics is not None and metrics_md:
        out += ["", "## Metrics", "", metrics_md]
    if result.filter_events:
        out += ["", "## Output filter events", ""]
        out += [
            f"- [{fmt_ts(f.t)}] {f.rule}: {f.action} (matched {f.snippet!r})"
            for f in result.filter_events
        ]
    out += ["", "## Transcript", ""]
    ordered = sorted(lines, key=lambda line: line.t)
    out += [render_line(line) + "  " for line in ordered] or ["(no speech captured)"]
    return "\n".join(out) + "\n"
