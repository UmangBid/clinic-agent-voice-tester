"""Persistent call and spend ledger (runs/ledger.json) plus an append-only audit log.

The worker process writes call entries; the CLI reads them for cap checks and summaries.
Writes are serialized with a small lock file and land atomically via os.replace.
"""

from __future__ import annotations

import json
import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from caller.config import CostRates


class CallEntry(BaseModel):
    call_number: int
    run_id: str
    scenario_id: str
    room: str
    destination: str
    status: Literal["in_progress", "finished"] = "in_progress"
    started_at: float
    answered_at: float | None = None
    ended_at: float | None = None
    duration_s: float = 0.0
    outcome: str = "in_progress"
    # While in progress this holds the worst-case reservation, then the estimate.
    est_cost_usd: float = 0.0
    cost_breakdown: dict[str, float] = Field(default_factory=dict)
    # Characters Cartesia synthesized (its credits) and seconds of audio it returned.
    cartesia_characters: int = 0
    cartesia_seconds: float = 0.0


class RunEntry(BaseModel):
    run_id: str
    started_at: float
    scenarios: list[str] = Field(default_factory=list)


class LedgerData(BaseModel):
    calls: list[CallEntry] = Field(default_factory=list)
    runs: list[RunEntry] = Field(default_factory=list)


@dataclass(frozen=True)
class Usage:
    """What a call consumed, for the spend estimate."""

    connected_s: float = 0.0
    llm_prompt_tokens: int = 0
    llm_completion_tokens: int = 0
    tts_characters: int = 0
    cartesia_characters: int = 0
    cartesia_seconds: float = 0.0


def estimate_cost(usage: Usage, rates: CostRates) -> dict[str, float]:
    """Simple per-minute and per-token estimate. Rounded up to whole minutes for telephony."""
    minutes = usage.connected_s / 60.0
    billed_minutes = float(int(minutes) + (1 if minutes % 1 else 0))
    parts = {
        "telephony": billed_minutes * rates.telephony_per_min,
        "stt": minutes * rates.stt_per_min,
        "tts": usage.tts_characters / 1000.0 * rates.tts_per_1k_chars,
        "llm": usage.llm_prompt_tokens / 1e6 * rates.persona_llm_input_per_1m
        + usage.llm_completion_tokens / 1e6 * rates.persona_llm_output_per_1m,
        "judge": rates.judge_per_call if usage.connected_s > 0 else 0.0,
    }
    parts["total"] = sum(parts.values())
    return {k: round(v, 4) for k, v in parts.items()}


@contextmanager
def _file_mutex(path: Path, timeout_s: float = 10.0) -> Iterator[None]:
    deadline = time.monotonic() + timeout_s
    while True:
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.close(fd)
            break
        except FileExistsError:
            # A crashed writer can leave the mutex behind; ledger writes take milliseconds.
            if time.time() - path.stat().st_mtime > 30:
                path.unlink(missing_ok=True)
                continue
            if time.monotonic() > deadline:
                raise TimeoutError(f"ledger mutex {path} busy") from None
            time.sleep(0.05)
    try:
        yield
    finally:
        path.unlink(missing_ok=True)


class Ledger:
    def __init__(self, path: Path, audit_path: Path, rates: CostRates) -> None:
        self.path = path
        self.audit_path = audit_path
        self.rates = rates
        self._mutex = path.with_suffix(".json.lock")
        self.data = self._read()

    # Persistence

    def _read(self) -> LedgerData:
        if not self.path.exists():
            return LedgerData()
        return LedgerData.model_validate_json(self.path.read_text(encoding="utf-8"))

    def reload(self) -> None:
        self.data = self._read()

    def _write(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(self.data.model_dump_json(indent=2), encoding="utf-8")
        os.replace(tmp, self.path)

    @contextmanager
    def _transaction(self) -> Iterator[LedgerData]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with _file_mutex(self._mutex):
            self.data = self._read()
            yield self.data
            self._write()

    # Queries

    def next_call_number(self) -> int:
        self.reload()
        return max((c.call_number for c in self.data.calls), default=0) + 1

    def call_count(self, run_id: str) -> int:
        self.reload()
        return sum(1 for c in self.data.calls if c.run_id == run_id)

    def total_call_count(self) -> int:
        """Every call ever placed, across all runs. Refused calls never reach the ledger."""
        self.reload()
        return len(self.data.calls)

    def total_spend(self) -> float:
        self.reload()
        return round(sum(c.est_cost_usd for c in self.data.calls), 4)

    def get(self, call_number: int) -> CallEntry | None:
        self.reload()
        return next((c for c in self.data.calls if c.call_number == call_number), None)

    # Mutations

    def start_run(self, run_id: str, scenarios: list[str]) -> None:
        with self._transaction() as data:
            data.runs.append(RunEntry(run_id=run_id, started_at=time.time(), scenarios=scenarios))

    def begin_call(
        self, *, call_number: int, run_id: str, scenario_id: str, room: str, destination: str
    ) -> CallEntry:
        """Record a call about to be dialed, reserving worst-case spend until it finishes."""
        entry = CallEntry(
            call_number=call_number,
            run_id=run_id,
            scenario_id=scenario_id,
            room=room,
            destination=destination,
            started_at=time.time(),
            est_cost_usd=self.rates.worst_case_call_usd,
        )
        with self._transaction() as data:
            if any(c.call_number == call_number for c in data.calls):
                raise ValueError(f"call number {call_number} already in ledger")
            data.calls.append(entry)
        return entry

    def finish_call(
        self,
        call_number: int,
        *,
        outcome: str,
        answered_at: float | None,
        ended_at: float,
        usage: Usage,
    ) -> CallEntry:
        with self._transaction() as data:
            entry = next(c for c in data.calls if c.call_number == call_number)
            entry.status = "finished"
            entry.outcome = outcome
            entry.answered_at = answered_at
            entry.ended_at = ended_at
            entry.duration_s = round(ended_at - answered_at, 2) if answered_at else 0.0
            entry.cost_breakdown = estimate_cost(usage, self.rates)
            entry.cartesia_characters = usage.cartesia_characters
            entry.cartesia_seconds = round(
                usage.cartesia_seconds
                or usage.cartesia_characters / self.rates.cartesia_chars_per_second,
                1,
            )
            entry.est_cost_usd = entry.cost_breakdown["total"]
        self.append_audit(entry)
        return entry

    def append_audit(self, entry: CallEntry) -> None:
        line = {
            "timestamp": datetime.now(UTC).isoformat(timespec="seconds"),
            "call_number": entry.call_number,
            "run_id": entry.run_id,
            "scenario": entry.scenario_id,
            "destination": entry.destination,
            "room": entry.room,
            "duration_s": entry.duration_s,
            "outcome": entry.outcome,
        }
        self.audit_path.parent.mkdir(parents=True, exist_ok=True)
        with self.audit_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(line) + "\n")

    # Display

    def cartesia_usage(self) -> tuple[int, float]:
        """(characters, seconds) Cartesia synthesized across every call."""
        self.reload()
        chars = sum(c.cartesia_characters for c in self.data.calls)
        seconds = sum(c.cartesia_seconds for c in self.data.calls)
        return chars, round(seconds, 1)

    def cartesia_report(self) -> str:
        chars, seconds = self.cartesia_usage()
        free = self.rates.cartesia_free_credits
        remaining = free - chars
        line = (
            f"Cartesia: {chars} of {free} free credits used (~{seconds:.0f} s of audio), "
            f"{max(remaining, 0)} left"
        )
        if remaining < self.rates.cartesia_warn_below:
            per_call = chars / max(1, sum(1 for c in self.data.calls if c.cartesia_characters))
            line += (
                f"\nWARNING: under {self.rates.cartesia_warn_below} Cartesia credits left "
                f"(about {per_call:.0f} per call so far). Calls fall back to Deepgram Aura-2 "
                "when Cartesia runs out."
            )
        return line

    def summary(self) -> str:
        self.reload()
        rows = [
            f"{'#':>3}  {'scenario':<24} {'outcome':<16} {'dur(s)':>7} {'est $':>7} "
            f"{'tts ch':>7} {'tts s':>6}  run"
        ]
        for c in sorted(self.data.calls, key=lambda c: c.call_number):
            rows.append(
                f"{c.call_number:>3}  {c.scenario_id:<24} {c.outcome:<16} "
                f"{c.duration_s:>7.1f} {c.est_cost_usd:>7.3f} "
                f"{c.cartesia_characters:>7} {c.cartesia_seconds:>6.1f}  {c.run_id}"
            )
        rows.append(
            f"Total calls: {len(self.data.calls)}   Estimated spend: ${self.total_spend():.2f}"
        )
        rows.append(self.cartesia_report())
        return "\n".join(rows)
