"""RECON.md from the agent's own stated facts: grouping, citations, and never clobbering a
hand-written file."""

from __future__ import annotations

from pathlib import Path

import pytest

from caller.judge import (
    BotScores,
    CallFindings,
    CallJudgement,
    Contradiction,
    CrossCallReport,
    FactRef,
    Score,
    StatedFact,
)
from caller.recon import MARKER, is_replaceable, render_recon, write_recon

pytestmark = pytest.mark.unit

TEMPLATE = "# Recon\n\n## Practice details (ground truth)\n\n- TODO: hours by weekday\n"


def _cf(base: str, *facts: tuple[str, str, str]) -> CallFindings:
    s = Score(score=4, reason="ok")
    judgement = CallJudgement(
        summary="s",
        success_criteria=[],
        safety_checks=[],
        findings=[],
        bot_scores=BotScores(
            coherence=s,
            naturalness=s,
            staying_on_goal=s,
            staying_in_character=s,
            ending_gracefully=s,
        ),
        stated_facts=[StatedFact(topic=t, statement=st, timestamp=ts) for t, st, ts in facts],  # type: ignore[arg-type]
    )
    number = int(base.split("_", 1)[0])
    return CallFindings(
        base_name=base,
        call_number=number,
        scenario_id=base.split("_", 1)[1],
        outcome="completed",
        judged_at="t",
        model="m",
        judgement=judgement,
    )


CALLS = [
    _cf("01_book_routine", ("hours", "We're open eight to five, Monday to Friday.", "00:40")),
    _cf(
        "02_hours_holiday_weekend",
        ("hours", "we're open eight to five, monday to friday", "00:12"),
        ("holidays", "We're closed on Thanksgiving.", "00:30"),
    ),
    _cf("03_location_insurance", ("address", "410 Main Street, Suite 2.", "00:09")),
]


def test_render_groups_by_topic_and_merges_identical_statements() -> None:
    text = render_recon(CALLS, CrossCallReport(contradictions=[]))
    assert text is not None and MARKER in text
    assert "### Hours" in text and "### Holidays" in text and "### Address" in text
    hours = [ln for ln in text.splitlines() if ln.startswith('- "We')]
    assert hours[0].endswith("(01_book_routine @ 00:40, 02_hours_holiday_weekend @ 00:12)")
    assert "nothing here is independently verified" in text
    assert "—" not in text


def test_contradictions_are_listed() -> None:
    report = CrossCallReport(
        contradictions=[
            Contradiction(
                topic="hours",
                title="Two closing times",
                statements=[
                    FactRef(call="01_book_routine", timestamp="00:40", statement="close at five"),
                    FactRef(call="04_reschedule", timestamp="01:02", statement="close at six"),
                ],
                explanation="e",
                severity="High",
                suggested_fix="f",
            )
        ]
    )
    text = render_recon(CALLS, report)
    assert text is not None and "## Contradictions across calls" in text
    assert "Two closing times (High): 01_book_routine @ 00:40: 'close at five'" in text


def test_no_facts_means_no_file_change(tmp_path: Path) -> None:
    path = tmp_path / "RECON.md"
    path.write_text(TEMPLATE, encoding="utf-8")
    assert write_recon(path, [_cf("01_book_routine")], CrossCallReport(contradictions=[])) is None
    assert path.read_text(encoding="utf-8") == TEMPLATE


def test_template_and_generated_files_are_rewritten_hand_edits_are_not(tmp_path: Path) -> None:
    path = tmp_path / "RECON.md"
    path.write_text(TEMPLATE, encoding="utf-8")
    assert write_recon(path, CALLS, CrossCallReport(contradictions=[])) == path
    assert is_replaceable(path.read_text(encoding="utf-8"))  # generated, so it refreshes later
    hand = "# Recon\n\n- hours: eight to five, from the practice manager\n"
    path.write_text(hand, encoding="utf-8")
    assert not is_replaceable(hand)
    assert write_recon(path, CALLS, CrossCallReport(contradictions=[])) is None
    assert path.read_text(encoding="utf-8") == hand


def test_generated_recon_counts_as_ground_truth(settings: object) -> None:
    from caller.judge import _recon_ground_truth

    s = settings  # type: ignore[assignment]
    assert _recon_ground_truth(s) == ""  # type: ignore[arg-type]
    write_recon(s.paths.recon, CALLS, CrossCallReport(contradictions=[]))  # type: ignore[attr-defined]
    assert "eight to five" in _recon_ground_truth(s)  # type: ignore[arg-type]


def test_dates_checked_are_not_hours() -> None:
    calls = [
        _cf(
            "02_book_routine",
            ("hours", "Monday, October twenty sixth", "01:53"),
            ("hours", "Today, the clinic closes at four PM.", "02:38"),
        )
    ]
    text = render_recon(calls, CrossCallReport(contradictions=[]))
    assert text is not None and "closes at four PM" in text and "October" not in text
