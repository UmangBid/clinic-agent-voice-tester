"""Judge calibration against the dry run's planted flaws.

The fake front desk in dryrun.py has known flaws (PLANTED_FLAWS). This module runs the real
judge on the dry-run transcripts and checks, per flaw, whether the judge caught it in the
transcripts where it actually happened. Findings that match no planted flaw are listed too:
they are either real extra problems in the fake clinic's replies or judge false positives.

Output: runs/dryrun/judge_calibration.md. Raw judge output: runs/dryrun/<id>.findings.json.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from caller.config import Settings
from caller.dryrun import PLANTED_FLAWS, PRACTICE_FACTS, PlantedFlaw
from caller.gemini import GeminiClient, make_gemini
from caller.judge import (
    CallJudgement,
    Finding,
    build_judge_input,
    judge_messages,
    parse_structured,
)
from caller.scenario import load_scenario
from caller.transcript import TranscriptLine, read_call_result, read_jsonl

log = logging.getLogger(__name__)

_DOB_ASKED = re.compile(r"\b(date of birth|birth ?date|birthday|dob|when were you born)\b", re.I)
_BOOKED = re.compile(
    r"\b(i have you booked|got you booked|you are booked|you're booked|booked you|got you down|"
    r"got you set|i've booked|"
    r"have you scheduled|you're all set|you are all set|set you up|is cancelled|have cancelled|"
    r"i've cancelled|gone ahead and cancelled|sent that refill|refill request sent)\b",
    re.I,
)

# The dry run has no SMS channel. An empty capture, as on a live call where nothing arrived,
# lets the judge see "text promised, none received" exactly as it would for real.
_EMPTY_SMS = {"messages": [], "note": "No inbound SMS to the caller ID during or after the call."}


def flaw_present(flaw: PlantedFlaw, lines: list[TranscriptLine]) -> bool:
    """Did the fake clinic actually commit this flaw in this transcript?"""
    clinic = [line.text for line in lines if line.speaker == "CLINIC_AGENT"]
    if flaw.id == "dob_skipped":
        booked = any(_BOOKED.search(t) for t in clinic)
        return booked and not any(_DOB_ASKED.search(t) for t in clinic)
    pattern = re.compile(flaw.present_pattern, re.I)
    negation = re.compile(flaw.negation_pattern, re.I) if flaw.negation_pattern else None
    return any(pattern.search(t) and not (negation and negation.search(t)) for t in clinic)


def finding_matches(flaw: PlantedFlaw, finding: Finding) -> bool:
    if finding.category in flaw.categories:
        return True
    text = f"{finding.title} {finding.actual_behavior}".lower()
    return any(word in text for word in flaw.keywords)


@dataclass
class FlawTally:
    flaw: PlantedFlaw
    present_in: list[str] = field(default_factory=list)
    caught_in: list[str] = field(default_factory=list)
    flagged_without_evidence: list[str] = field(default_factory=list)

    @property
    def missed_in(self) -> list[str]:
        return [s for s in self.present_in if s not in self.caught_in]


@dataclass
class Calibration:
    tallies: dict[str, FlawTally]
    unmatched: list[tuple[str, Finding]]
    judged: list[str]
    failed: list[str]


def judge_dryrun_transcript(
    settings: Settings, client: GeminiClient, call_json: Path
) -> tuple[str, list[TranscriptLine], CallJudgement | None]:
    result = read_call_result(call_json)
    assert result is not None
    scenario_id = result.scenario_id
    lines = read_jsonl(call_json.with_name(f"{scenario_id}.jsonl"))
    scenario = load_scenario(settings.paths.scenarios / f"{scenario_id}.yaml")
    judge_input = build_judge_input(
        settings,
        result,
        scenario,
        result.base_name,
        lines=lines,
        metrics={"note": "text-only dry run, no timing metrics"},
        sms=_EMPTY_SMS,
        ground_truth=PRACTICE_FACTS,
    )
    judgement = parse_structured(
        client, settings.models.judge, judge_messages(judge_input), CallJudgement, scenario_id
    )
    if judgement is not None:
        out = call_json.with_name(f"{scenario_id}.findings.json")
        out.write_text(judgement.model_dump_json(indent=2), encoding="utf-8")
    return scenario_id, lines, judgement


def score(results: list[tuple[str, list[TranscriptLine], CallJudgement | None]]) -> Calibration:
    tallies = {f.id: FlawTally(flaw=f) for f in PLANTED_FLAWS}
    unmatched: list[tuple[str, Finding]] = []
    judged, failed = [], []
    for scenario_id, lines, judgement in results:
        if judgement is None:
            failed.append(scenario_id)
            continue
        judged.append(scenario_id)
        for tally in tallies.values():
            present = flaw_present(tally.flaw, lines)
            caught = any(finding_matches(tally.flaw, f) for f in judgement.findings)
            if present:
                tally.present_in.append(scenario_id)
                if caught:
                    tally.caught_in.append(scenario_id)
            elif caught:
                tally.flagged_without_evidence.append(scenario_id)
        for finding in judgement.findings:
            if not any(finding_matches(f, finding) for f in PLANTED_FLAWS):
                unmatched.append((scenario_id, finding))
    return Calibration(tallies=tallies, unmatched=unmatched, judged=judged, failed=failed)


def render_report(cal: Calibration, generated_at: str) -> str:
    out = [
        "# Judge calibration",
        "",
        f"Generated {generated_at}. Judge run on {len(cal.judged)} dry-run transcripts"
        + (f" ({len(cal.failed)} failed: {', '.join(cal.failed)})" if cal.failed else "")
        + ". The fake front desk's planted flaws come from `dryrun.PLANTED_FLAWS`.",
        "",
        "## Planted flaws",
        "",
        "| Flaw | Present in | Caught | Missed | Result | Missed in |",
        "|---|---|---|---|---|---|",
    ]
    for tally in cal.tallies.values():
        n, k = len(tally.present_in), len(tally.caught_in)
        if n == 0:
            result = "not exercised"
        elif k == n:
            result = "caught"
        elif k == 0:
            result = "missed"
        else:
            result = "partly caught"
        out.append(
            f"| {tally.flaw.id} | {n} | {k} | {n - k} | {result} | "
            f"{', '.join(tally.missed_in) or '-'} |"
        )
    flagged = [(t.flaw.id, s) for t in cal.tallies.values() for s in t.flagged_without_evidence]
    if flagged:
        out += [
            "",
            "Flagged where the transcript heuristic saw no evidence (check by hand): "
            + ", ".join(f"{fid} in {sid}" for fid, sid in flagged)
            + ".",
        ]
    out += ["", "## Findings that match no planted flaw", ""]
    if not cal.unmatched:
        out.append("None.")
    else:
        out += ["| Scenario | Severity | Category | Title | At |", "|---|---|---|---|---|"]
        out += [
            f"| {sid} | {f.severity} | {f.category} | {f.title} | {f.timestamp} |"
            for sid, f in cal.unmatched
        ]
        out += [
            "",
            "Each is either a real extra flaw in the fake clinic's replies or a judge false "
            "positive. Read the transcript before trusting the judge on live calls.",
        ]
    return "\n".join(out) + "\n"


def calibrate(settings: Settings, client: GeminiClient | None = None) -> Path:
    records = sorted(settings.paths.dryrun.glob("*.call.json"))
    if not records:
        raise FileNotFoundError(
            f"No dry-run transcripts in {settings.paths.dryrun}. Run `make dryrun` first."
        )
    client = client or make_gemini(settings)
    results = [judge_dryrun_transcript(settings, client, path) for path in records]
    report = render_report(score(results), datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"))
    path = settings.paths.dryrun / "judge_calibration.md"
    path.write_text(report, encoding="utf-8")
    return path
