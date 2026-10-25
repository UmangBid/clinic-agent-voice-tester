"""REDACT_TERMS: vendor names said by the clinic agent never reach committed artifacts.

The tests use made-up names; the real ones live only in .env.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from caller.guardrails import REDACTED, redact

pytestmark = pytest.mark.unit

TERMS = ("Acme Voice Labs", "AVL")


@pytest.mark.parametrize(
    "said",
    [
        "Thanks for calling Pivot Point Orthopedics, part of Acme Voice Labs.",
        "part of acme voice labs. How may I help?",
        "part of AcmeVoice Labs, how may I help",
        "brought to you by A V L",
        "brought to you by A.V.L.",
        "brought to you by avl today",
        "Thanks for calling, part of acme voice l -- How may I help?",
        "part of Acme Voice Lab.",
    ],
)
def test_terms_are_redacted_however_transcribed(said: str) -> None:
    out = redact(said, TERMS)
    assert REDACTED in out
    assert "acme" not in out.lower() and "avl" not in out.lower().replace(" ", "")


def test_ordinary_words_survive() -> None:
    text = "I'd like to book a follow-up for my knee. Available Tuesday?"
    assert redact(text, TERMS) == text
    assert redact(text, ()) == text


def test_redact_command_rewrites_artifacts(settings: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from dataclasses import replace

    import caller.__main__ as cli

    keyed = replace(settings, redact_terms=TERMS)
    monkeypatch.setattr(cli, "load_settings", lambda **_: keyed)
    root: Path = settings.paths.root
    t = root / "artifacts" / "transcripts"
    t.mkdir(parents=True, exist_ok=True)
    line = {"t": 7.0, "speaker": "CLINIC_AGENT", "text": "Pivot Point, part of Acme Voice Labs."}
    (t / "02_book_routine.jsonl").write_text(json.dumps(line) + "\n", encoding="utf-8")
    (t / "02_book_routine.md").write_text("part of Acme Voice Labs\n", encoding="utf-8")
    assert cli.cmd_redact(None) == 0  # type: ignore[arg-type]
    for name in ("02_book_routine.jsonl", "02_book_routine.md"):
        assert "Acme" not in (t / name).read_text(encoding="utf-8")


def test_redacted_clinic_utterances_are_muted_on_the_clinic_channel_only(tmp_path: Path) -> None:
    import wave

    import numpy as np

    from caller.recorder import SAMPLE_RATE, mute_spans, redaction_spans
    from caller.transcript import TranscriptLine

    lines = [
        TranscriptLine(
            t=1.0, speaker="CLINIC_AGENT", text=f"Thanks for calling, part of {REDACTED}."
        ),
        TranscriptLine(t=4.0, speaker="PATIENT_BOT", text="Hi, I need a knee follow-up."),
        TranscriptLine(t=7.0, speaker="CLINIC_AGENT", text="Sure, what is your name?"),
    ]
    events = [{"t": 3.0, "kind": "clinic_speech_end"}, {"t": 8.5, "kind": "clinic_speech_end"}]
    spans = redaction_spans(lines, events)
    assert spans == [(0.75, 3.25)]

    wav = tmp_path / "call.wav"
    audio = np.full((SAMPLE_RATE * 10, 2), 1000, dtype="<i2")
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(audio.tobytes())
    assert mute_spans(wav, spans) == round(2.5 * SAMPLE_RATE)
    with wave.open(str(wav), "rb") as w:
        out = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").reshape(-1, 2)
    clinic, bot = out[:, 0], out[:, 1]
    assert not clinic[int(1 * SAMPLE_RATE) : int(3 * SAMPLE_RATE)].any()
    assert clinic[int(5 * SAMPLE_RATE)] == 1000 and bot.min() == 1000
