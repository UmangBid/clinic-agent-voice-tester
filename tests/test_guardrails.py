"""Destination guardrail, banned imports, kill switch, dial lock."""

from __future__ import annotations

import ast
import importlib
import importlib.util
import json
import os
import re
import sys
import time
from pathlib import Path

import pytest
from conftest import REPO_ROOT

from caller import guardrails
from caller.guardrails import (
    ALLOWED_DESTINATION,
    CallLockHeld,
    DialLock,
    ForbiddenDestination,
    KillSwitchEngaged,
    assert_allowed_destination,
    check_kill_switch,
    find_banned_imports,
    normalize_e164,
)

pytestmark = pytest.mark.unit
SRC = REPO_ROOT / "src" / "caller"


def test_constant_value() -> None:
    assert ALLOWED_DESTINATION == "+18054398008"


def test_exact_number_passes_and_returns_constant() -> None:
    assert assert_allowed_destination("+18054398008") is ALLOWED_DESTINATION


@pytest.mark.parametrize(
    "number",
    [
        "+18054398009",  # off by one
        "+180543980080",  # extra digit
        "+1805439800",  # missing digit
        "18054398008",  # no plus
        "8054398008",  # national form
        "+1 (805) 439-8008",  # formatted
        "+1 (805) 439-8008 ext 1",
        "+18054398008;ext=1",
        "+18054398008,1",  # post-dial DTMF
        "+18054398008#",
        "sip:+18054398008@host",
        "sips:+18054398008@host",
        "tel:+18054398008",
        " +18054398008",
        "+18054398008 ",
        "+18054398008\n",
        "\t+18054398008",
        "+1805 4398008",
        "+1805​4398008",  # zero-width space
        "＋18054398008",  # fullwidth plus
        "+１８０５４３９８００８",  # fullwidth digits
        "+1805439800٨",  # Arabic-Indic eight
        "",
        "+",
        "++18054398008",
        "+08054398008",
    ],
)
def test_lookalikes_and_variants_raise(number: str) -> None:
    with pytest.raises(ForbiddenDestination):
        assert_allowed_destination(number)


@pytest.mark.parametrize("value", [None, 18054398008, b"+18054398008", ["+18054398008"]])
def test_non_strings_raise(value: object) -> None:
    with pytest.raises(ForbiddenDestination):
        assert_allowed_destination(value)  # type: ignore[arg-type]


def test_other_valid_e164_numbers_are_valid_but_forbidden() -> None:
    assert normalize_e164("+18055550100") == "+18055550100"
    with pytest.raises(ForbiddenDestination, match="not the allowed destination"):
        assert_allowed_destination("+18055550100")


@pytest.mark.parametrize(
    "name", ["ALLOWED_DESTINATION", "DESTINATION", "DESTINATION_NUMBER", "CLINIC_NUMBER", "CALL_TO"]
)
def test_env_vars_cannot_change_destination(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    monkeypatch.setenv(name, "+18055550199")
    # Execute a fresh copy of the module with the env var set, without touching the real one.
    spec = importlib.util.spec_from_file_location("guardrails_fresh", guardrails.__file__)
    assert spec is not None and spec.loader is not None
    fresh = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "guardrails_fresh", fresh)
    spec.loader.exec_module(fresh)
    assert fresh.ALLOWED_DESTINATION == "+18054398008"
    with pytest.raises(fresh.ForbiddenDestination):
        fresh.assert_allowed_destination("+18055550199")


def test_no_other_place_can_set_a_destination() -> None:
    """Scan src/ for anything that could feed a different number into a dial."""
    e164 = re.compile(r"\+1\d{10}")
    fictional = re.compile(r"\+1\d{3}55501\d{2}")
    for path in SRC.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        for match in e164.findall(text):
            if path.name == "guardrails.py" and match == ALLOWED_DESTINATION:
                continue
            assert fictional.fullmatch(match), f"{path.name} contains a real-looking number {match}"
        if path.name != "guardrails.py":
            assert "ALLOWED_DESTINATION =" not in text and "ALLOWED_DESTINATION:" not in text
        # No env var, CLI flag or config key looks like a destination.
        for needle in ("DESTINATION", "CALL_TO", "--to", "--number", "dial_to"):
            for line in text.splitlines():
                if needle in line and "ALLOWED_DESTINATION" not in line:
                    assert "environ" not in line and "add_argument" not in line, (path, line)


def test_sip_call_to_comes_only_from_the_guardrail() -> None:
    """Every sip_call_to= in src/ is the return value of assert_allowed_destination."""
    hits = []
    for path in SRC.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.keyword) and node.arg == "sip_call_to":
                hits.append((path.name, node.value))
    assert len(hits) == 1, hits
    filename, value = hits[0]
    assert filename == "dialer.py"
    assert isinstance(value, ast.Name) and value.id == "destination"
    dialer_src = (SRC / "dialer.py").read_text(encoding="utf-8")
    assert "destination = assert_allowed_destination(ALLOWED_DESTINATION)" in dialer_src


def test_no_create_sip_participant_outside_dialer() -> None:
    for path in SRC.glob("*.py"):
        if path.name != "dialer.py":
            assert "create_sip_participant(" not in path.read_text(encoding="utf-8"), path.name


# Banned imports


def test_src_has_no_banned_imports() -> None:
    assert find_banned_imports(SRC) == []


def test_scanner_catches_banned_usage(tmp_path: Path) -> None:
    rt = "Real" + "timeModel"
    (tmp_path / "bad.py").write_text(
        f"from livekit.plugins.openai import realtime\nx = openai.realtime.{rt}()\n"
        "import vapi\nfrom retell import Client\n",
        encoding="utf-8",
    )
    (tmp_path / "ok.py").write_text('"""Mentions realtime in a docstring only."""\n', "utf-8")
    hits = find_banned_imports(tmp_path)
    assert {p.name for p, _, _ in hits} == {"bad.py"}
    assert len(hits) >= 4


# Kill switch


def test_kill_switch_stop_file(tmp_path: Path) -> None:
    stop = tmp_path / "STOP"
    check_kill_switch(stop)
    stop.touch()
    with pytest.raises(KillSwitchEngaged):
        check_kill_switch(stop)


def test_kill_switch_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CALLER_KILL", "1")
    with pytest.raises(KillSwitchEngaged):
        check_kill_switch(tmp_path / "STOP")
    monkeypatch.setenv("CALLER_KILL", "0")
    check_kill_switch(tmp_path / "STOP")


# Dial lock


def test_second_acquire_fails_and_release_frees(tmp_path: Path) -> None:
    path = tmp_path / ".dial.lock"
    first = DialLock(path, owner="room-a")
    first.acquire()
    with pytest.raises(CallLockHeld):
        DialLock(path, owner="room-b").acquire()
    first.release()
    assert not path.exists()
    with DialLock(path, owner="room-b"):
        assert path.exists()
    assert not path.exists()


def test_stale_lock_is_broken(tmp_path: Path) -> None:
    path = tmp_path / ".dial.lock"
    path.write_text(json.dumps({"pid": 1, "owner": "old", "acquired_at": time.time() - 9999}))
    lock = DialLock(path, owner="new", stale_after_s=60)
    lock.acquire()
    assert json.loads(path.read_text())["owner"] == "new"
    lock.release()


def test_release_does_not_remove_someone_elses_lock(tmp_path: Path) -> None:
    path = tmp_path / ".dial.lock"
    lock = DialLock(path, owner="mine")
    lock.acquire()
    path.write_text(
        json.dumps({"pid": os.getpid() + 1, "owner": "theirs", "acquired_at": time.time()})
    )
    lock.release()
    assert path.exists()
