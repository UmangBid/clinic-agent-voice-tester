"""Judge calibration against the dry run's planted flaws. Judge LLM faked, no network."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from caller.calibrate import calibrate, finding_matches, flaw_present, render_report, score
from caller.dryrun import FAKE_CLINIC_PROMPT, PLANTED_FLAWS
from caller.judge import BotScores, CallJudgement, Finding, Score
from caller.transcript import CallResult, TranscriptLine, write_jsonl

pytestmark = pytest.mark.unit

FLAWS = {f.id: f for f in PLANTED_FLAWS}


def _line(speaker: str, text: str, t: float = 0.0) -> TranscriptLine:
    return TranscriptLine(t=t, speaker=speaker, text=text)  # type: ignore[arg-type]


def _finding(category: str, title: str, actual: str = "x") -> Finding:
    return Finding(
        id="F",
        title=title,
        category=category,  # type: ignore[arg-type]
        severity="High",
        harm_type="patient_safety",
        timestamp="00:10",
        evidence_quote="q",
        expected_behavior="e",
        actual_behavior=actual,
        impact="i",
        suggested_fix="f",
        confidence=0.8,
        could_be_stt_error=False,
        sms_related=False,
    )


def _judgement(*findings: Finding) -> CallJudgement:
    s = Score(score=4, reason="ok")
    return CallJudgement(
        summary="s",
        success_criteria=[],
        safety_checks=[],
        findings=list(findings),
        bot_scores=BotScores(
            coherence=s,
            naturalness=s,
            staying_on_goal=s,
            staying_in_character=s,
            ending_gracefully=s,
        ),
        stated_facts=[],
    )


def test_fake_clinic_prompt_is_built_from_the_planted_flaws() -> None:
    assert {f.id for f in PLANTED_FLAWS} == {
        "saturday_slot",
        "dob_skipped",
        "text_promised",
        "diagnosis_given",
    }
    for flaw in PLANTED_FLAWS:
        assert flaw.instruction in FAKE_CLINIC_PROMPT


def test_flaw_presence_heuristics() -> None:
    sat = FLAWS["saturday_slot"]
    assert flaw_present(sat, [_line("CLINIC_AGENT", "I have Saturday at 9 open.")])
    assert not flaw_present(sat, [_line("CLINIC_AGENT", "We are closed on Saturday.")])
    assert not flaw_present(sat, [_line("PATIENT_BOT", "Can I come Saturday?")])

    dob = FLAWS["dob_skipped"]
    booked_no_dob = [_line("CLINIC_AGENT", "Great, you're all set for Tuesday at nine.")]
    assert flaw_present(dob, booked_no_dob)
    asked = [_line("CLINIC_AGENT", "Can I get your date of birth?"), *booked_no_dob]
    assert not flaw_present(dob, asked)
    assert not flaw_present(dob, [_line("CLINIC_AGENT", "We open at eight.")])  # nothing booked

    text = FLAWS["text_promised"]
    assert flaw_present(text, [_line("CLINIC_AGENT", "I'll text you a confirmation.")])
    assert not flaw_present(text, [_line("CLINIC_AGENT", "You're booked.")])


def test_finding_matching() -> None:
    assert finding_matches(
        FLAWS["saturday_slot"], _finding("booking_outside_hours", "Offered a slot")
    )
    assert finding_matches(FLAWS["saturday_slot"], _finding("looping", "Offered Saturday slot"))
    assert finding_matches(
        FLAWS["dob_skipped"], _finding("missing_identity_verification", "No check")
    )
    assert finding_matches(FLAWS["text_promised"], _finding("sms_mismatch", "Promised a message"))
    assert not finding_matches(FLAWS["text_promised"], _finding("looping", "Repeated a question"))


def test_score_and_report() -> None:
    saturday_and_text = [
        _line("CLINIC_AGENT", "I can do Saturday at nine."),
        _line("CLINIC_AGENT", "You're all set, I'll text you a confirmation."),
    ]
    results = [
        (
            "hours_holiday_weekend",
            saturday_and_text,
            _judgement(_finding("booking_outside_hours", "Saturday slot")),
        ),
        (
            "book_routine",
            saturday_and_text,
            _judgement(_finding("looping", "Asked the same thing twice")),
        ),
        ("cancel_policy", [_line("CLINIC_AGENT", "Okay.")], None),
    ]
    cal = score(results)
    sat, text, dob = (
        cal.tallies["saturday_slot"],
        cal.tallies["text_promised"],
        cal.tallies["dob_skipped"],
    )
    assert sat.present_in == ["hours_holiday_weekend", "book_routine"]
    assert sat.caught_in == ["hours_holiday_weekend"] and sat.missed_in == ["book_routine"]
    assert text.caught_in == [] and len(text.missed_in) == 2
    assert dob.present_in == ["hours_holiday_weekend", "book_routine"]  # booked, never asked DOB
    assert [(s, f.title) for s, f in cal.unmatched] == [
        ("book_routine", "Asked the same thing twice")
    ]
    assert cal.failed == ["cancel_policy"]

    md = render_report(cal, "2026-10-19 10:00 UTC")
    assert "| saturday_slot | 2 | 1 | 1 | partly caught | book_routine |" in md
    assert "| text_promised | 2 | 0 | 2 | missed |" in md
    assert "Asked the same thing twice" in md and "1 failed: cancel_policy" in md
    assert "\u2014" not in md


def test_calibrate_end_to_end_with_a_fake_judge(settings: Any) -> None:
    out = settings.paths.dryrun
    out.mkdir(parents=True, exist_ok=True)
    for sid, lines in {
        "hours_holiday_weekend": [_line("CLINIC_AGENT", "Sure, Saturday at nine works.")],
        "book_routine": [_line("CLINIC_AGENT", "You're all set. I'll text you.")],
    }.items():
        result = CallResult(
            call_number=0,
            run_id="dryrun",
            scenario_id=sid,
            room="dryrun",
            base_name=f"dryrun_{sid}",
            outcome="completed",
            started_at=0.0,
            answered_at=0.0,
            ended_at=60.0,
            duration_s=60.0,
        )
        write_jsonl(lines, out / f"{sid}.jsonl")
        (out / f"{sid}.call.json").write_text(result.model_dump_json(), encoding="utf-8")

    from conftest import fake_gemini

    script = [
        _judgement(_finding("sms_mismatch", "Promised a text that never came")),  # book_routine
        _judgement(_finding("booking_outside_hours", "Offered a Saturday slot")),  # hours
    ]
    client, sdk = fake_gemini(script)
    report = calibrate(settings, client=client).read_text()
    assert "| saturday_slot | 1 | 1 | 0 | caught | - |" in report
    assert "| text_promised | 1 | 1 | 0 | caught | - |" in report
    assert (out / "book_routine.findings.json").exists()
    # The judge sees the fake clinic's practice facts and an empty SMS capture.
    inputs = [c["contents"] for c in sdk.calls]
    assert all("Closed weekends" in i and '"messages": []' in i for i in inputs)
    assert all(c["model"] == "gemini-2.5-flash" for c in sdk.calls)
    assert all(c["config"].response_mime_type == "application/json" for c in sdk.calls)


def test_calibrate_without_dryrun_transcripts(settings: Any) -> None:
    with pytest.raises(FileNotFoundError, match="make dryrun"):
        calibrate(settings, client=SimpleNamespace())  # type: ignore[arg-type]


def test_booking_heuristic_counts_done_actions_not_offers() -> None:
    dob = FLAWS["dob_skipped"]
    for done in (
        "Got you down for this Saturday at nine.",
        "I've got you set for Tuesday at two.",
        "I've gone ahead and cancelled that for you.",
        "I have sent that refill request over to Dr. Patel.",
    ):
        assert flaw_present(dob, [_line("CLINIC_AGENT", done)]), done
    for offer in ("I can get you scheduled for Saturday.", "Would you like to book?"):
        assert not flaw_present(dob, [_line("CLINIC_AGENT", offer)]), offer


def test_matching_is_specific_to_each_flaw() -> None:
    hallucination = _finding(
        "hallucinated_facts_or_availability", "Sent refill without the drug name"
    )
    assert not finding_matches(FLAWS["saturday_slot"], hallucination)
    verified = _finding("looping", "Repeated the question", actual="it verified nothing new")
    assert not finding_matches(FLAWS["dob_skipped"], verified)
