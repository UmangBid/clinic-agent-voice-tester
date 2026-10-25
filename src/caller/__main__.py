"""CLI: python -m caller <command>.

Commands
  run --scenario <id|all>     place calls, one at a time, then judge (unless --no-judge)
  worker [dev|start]          run the LiveKit worker on its own (two-process mode)
  dryrun --scenario <id|all>  text-only persona vs fake front desk, no telephony
  analyze --call <NN|all>     judge recorded calls and write the bug report draft
  calibrate                   judge dry-run transcripts against the planted flaws
  list                        list scenarios
  ledger                      show calls and estimated spend so far
  purge --days N              delete per-call run folders older than N days
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import secrets
import shutil
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from caller.config import ConfigError, Settings, load_settings
from caller.guardrails import (
    GuardrailError,
    check_caps,
    check_kill_switch,
    lock_is_held,
    preflight,
    setup_logging,
)
from caller.ledger import Ledger
from caller.scenario import Scenario, load_all, select
from caller.transcript import CallResult, artifact_base, read_call_result

log = logging.getLogger("caller")

LOCK_WAIT_S = 60
WORKER_REGISTER_TIMEOUT_S = 45
ABORT_WAIT_S = 25


# Helpers


def _ledger(settings: Settings) -> Ledger:
    return Ledger(settings.paths.ledger, settings.paths.audit, settings.costs)


def _placeholder_voices(scenarios: list[Scenario]) -> list[str]:
    return [f"{s.id} ({s.persona.voice_id})" for s in scenarios if s.persona.has_placeholder_voice]


def _room_name(base: str) -> str:
    return f"clinic-test-{base.replace('_', '-')}-{secrets.token_hex(3)}"


@dataclass
class ActiveCall:
    room: str
    call_dir: Path


async def _start_inprocess_worker() -> tuple[asyncio.Task[None], object]:
    """Run the AgentServer inside this process. Jobs still run in child processes."""
    from caller.agent import server  # heavy import, only when placing calls

    registered = asyncio.Event()
    server.on("worker_registered", lambda *_: registered.set())
    # Same call the LiveKit CLI makes (cli._run_worker awaits server.run(devmode, unregistered)).
    task = asyncio.create_task(server.run(devmode=False), name="agent-server")
    try:
        await asyncio.wait_for(registered.wait(), WORKER_REGISTER_TIMEOUT_S)
    except TimeoutError:
        task.cancel()
        raise RuntimeError(
            "Worker did not register with LiveKit in time. Check LIVEKIT_* in .env, or run "
            "`python -m caller worker start` in another terminal and use --external-worker."
        ) from None
    log.info("in-process worker registered")
    return task, server


async def _stop_worker(task: asyncio.Task[None] | None, server: object | None) -> None:
    if server is not None:
        try:
            await server.aclose()  # type: ignore[attr-defined]
        except Exception:
            log.warning("worker close failed", exc_info=True)
    if task is not None:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


async def _wait_for_result(call_dir: Path, timeout_s: float) -> CallResult | None:
    deadline = time.monotonic() + timeout_s
    path = call_dir / "result.json"
    while time.monotonic() < deadline:
        result = read_call_result(path)
        if result is not None:
            return result
        await asyncio.sleep(1.0)
    return None


async def _wait_for_lock(settings: Settings) -> None:
    stale = settings.caps.max_call_seconds + 300
    deadline = time.monotonic() + LOCK_WAIT_S
    while lock_is_held(settings.paths.dial_lock, stale):
        if time.monotonic() > deadline:
            raise GuardrailError(
                f"Dial lock still held after {LOCK_WAIT_S}s: {settings.paths.dial_lock}"
            )
        await asyncio.sleep(2.0)


async def _abort_call(lkapi: object, active: ActiveCall) -> None:
    """Ctrl-C: mark the call aborted, hang up by deleting the room, wait for finalization."""
    from livekit import api

    print(f"\nHanging up {active.room} and finalizing artifacts...", flush=True)
    active.call_dir.mkdir(parents=True, exist_ok=True)
    (active.call_dir / "ABORT").write_text("operator pressed Ctrl-C\n", encoding="utf-8")
    try:
        await lkapi.room.delete_room(api.DeleteRoomRequest(room=active.room))  # type: ignore[attr-defined]
    except Exception:
        log.warning("delete_room during abort failed", exc_info=True)
    result = await _wait_for_result(active.call_dir, ABORT_WAIT_S)
    print("Finalized." if result else "Worker did not confirm finalization in time.", flush=True)


def _print_result(result: CallResult | None, base: str) -> None:
    if result is None:
        print(f"  {base}: no result (worker did not report back)", flush=True)
        return
    print(
        f"  {base}: {result.outcome} ({result.end_reason}), {result.duration_s:.0f}s, "
        f"{result.turns} bot turns, goal {result.goal_status}",
        flush=True,
    )


# Commands


async def _run_calls(
    args: argparse.Namespace, settings: Settings, scenarios: list[Scenario]
) -> list[CallResult]:
    from livekit import api

    from caller.dialer import DispatchMetadata, dispatch_call
    from caller.sms import SmsPoller, window_for_call

    ledger = _ledger(settings)
    run_id = datetime.now().strftime("run-%Y%m%d-%H%M%S")
    preflight(ledger, run_id, settings.caps, settings.costs, settings.paths)
    ledger.start_run(run_id, [s.id for s in scenarios])
    sms_enabled = bool(settings.secrets.twilio_account_sid and settings.secrets.twilio_auth_token)
    if not sms_enabled:
        print("Twilio credentials missing: SMS pull is disabled for this run.")

    worker_task, server = (None, None)
    if not args.external_worker:
        worker_task, server = await _start_inprocess_worker()

    lkapi = api.LiveKitAPI(
        settings.secrets.livekit_url,
        settings.secrets.livekit_api_key,
        settings.secrets.livekit_api_secret,
    )
    results: list[CallResult] = []
    pollers: list[SmsPoller] = []
    active: ActiveCall | None = None
    try:
        for i, scenario in enumerate(scenarios):
            if i > 0:
                print(f"Cooldown {settings.caps.cooldown_seconds}s...", flush=True)
                await asyncio.sleep(settings.caps.cooldown_seconds)
            check_kill_switch(settings.paths.stop_file)
            check_caps(ledger, run_id, settings.caps, settings.costs)
            await _wait_for_lock(settings)

            call_number = ledger.next_call_number()
            base = artifact_base(call_number, scenario.id)
            active = ActiveCall(room=_room_name(base), call_dir=settings.paths.calls / base)
            print(f"[{i + 1}/{len(scenarios)}] {base}: dialing...", flush=True)
            meta = DispatchMetadata(
                scenario_id=scenario.id, call_number=call_number, run_id=run_id, pilot=args.pilot
            )
            await dispatch_call(
                lkapi, agent_name=settings.dialing.agent_name, room_name=active.room, metadata=meta
            )
            budget = (
                scenario.effective_max_duration(settings.caps.max_call_seconds)
                + settings.dialing.ringing_timeout_s * (settings.dialing.setup_retries + 1)
                + settings.timing.result_wait_margin
            )
            result = await _wait_for_result(active.call_dir, budget)
            _print_result(result, base)
            if result is None:
                await lkapi.room.delete_room(api.DeleteRoomRequest(room=active.room))
                active = None
                continue
            active = None
            results.append(result)
            if result.outcome == "refused":
                print(f"Worker guardrail refused the call: {result.end_reason}. Stopping run.")
                break
            if sms_enabled and result.answered_at is not None:
                poller = SmsPoller(
                    settings, window_for_call(base, result.started_at, result.ended_at, settings)
                )
                poller.start()
                pollers.append(poller)
    except asyncio.CancelledError:
        if active is not None:
            await _abort_call(lkapi, active)
        raise
    finally:
        await lkapi.aclose()
        await _stop_worker(worker_task, server)
    # Pollers are daemon threads that give early visibility; the final sweep is authoritative.
    return results


def _final_sms_sweep(settings: Settings, results: list[CallResult]) -> None:
    from caller.sms import final_sweep, window_for_call

    connected = [r for r in results if r.answered_at is not None]
    if not connected:
        return
    windows = []
    for idx, r in enumerate(connected):
        nxt = connected[idx + 1].started_at if idx + 1 < len(connected) else None
        windows.append(window_for_call(r.base_name, r.started_at, r.ended_at, settings, nxt))
    wait = max(w.end.timestamp() for w in windows) - time.time()
    if wait > 0:
        print(
            f"Waiting {wait:.0f}s for late SMS before the final sweep (Ctrl-C to skip)...",
            flush=True,
        )
        try:
            time.sleep(wait)
        except KeyboardInterrupt:
            print("Skipped waiting; sweeping now.")
    final_sweep(settings, windows)


def cmd_run(args: argparse.Namespace) -> int:
    settings = load_settings(require=("call",))
    scenarios = select(settings.paths.scenarios, args.scenario)
    placeholders = _placeholder_voices(scenarios)
    if placeholders:
        print(
            "Fill in Cartesia voice IDs before calling (see README):\n  "
            + "\n  ".join(placeholders)
        )
        return 2
    if len(scenarios) > settings.caps.max_calls_per_run:
        print(
            f"{len(scenarios)} scenarios exceed "
            f"MAX_CALLS_PER_RUN={settings.caps.max_calls_per_run}."
        )
        return 2
    remaining = settings.caps.max_calls_total - _ledger(settings).total_call_count()
    if len(scenarios) > remaining:
        print(
            f"{len(scenarios)} scenarios but only {max(remaining, 0)} calls left under "
            f"MAX_CALLS_TOTAL={settings.caps.max_calls_total}."
        )
        return 2
    if shutil.which("ffmpeg") is None:
        print("Warning: ffmpeg not found. Calls will keep WAV files only, no MP3s.")
    if not settings.redact_terms:
        print(
            "Warning: REDACT_TERMS is empty in .env. The clinic agent says its vendor's name in "
            "its greeting, and transcripts will keep it until you set REDACT_TERMS and run "
            "`python -m caller redact`."
        )
    try:
        results = asyncio.run(_run_calls(args, settings, scenarios))
    except KeyboardInterrupt:
        print("Run interrupted.")
        return 130
    if settings.secrets.twilio_account_sid and settings.secrets.twilio_auth_token:
        _final_sms_sweep(settings, results)
    judged = [r for r in results if r.answered_at is not None]
    if judged and not args.no_judge:
        from caller.judge import analyze

        which = ",".join(str(r.call_number) for r in judged)
        draft = analyze(settings, which)
        print(f"Judge done. Draft: {draft}")
    print(_ledger(settings).summary())
    return 0


def cmd_worker(args: argparse.Namespace) -> int:
    load_settings(require=("call",))
    from livekit.agents import cli

    from caller.agent import server

    # The LiveKit CLI parses sys.argv itself.
    sys.argv = [sys.argv[0], args.mode]
    # run_app is deprecated in favor of `lk agent` but still registers "start" and "dev".
    cli.run_app(server)
    return 0


def cmd_dryrun(args: argparse.Namespace) -> int:
    from caller.dryrun import run_dryrun, summary_table
    from caller.gemini import format_usage, make_gemini, usage_on, usage_path

    settings = load_settings(require=("dryrun",))
    client = make_gemini(settings)
    reports = run_dryrun(settings, select(settings.paths.scenarios, args.scenario), client)
    print(summary_table(reports))
    print(f"Transcripts in {settings.paths.dryrun}")
    print(format_usage(client.requests, usage_on(usage_path(settings))))
    return 0


def cmd_analyze(args: argparse.Namespace) -> int:
    from caller.judge import analyze

    settings = load_settings(require=("judge",))
    print(f"Draft written to {analyze(settings, args.call)}")
    return 0


def cmd_calibrate(_: argparse.Namespace) -> int:
    from caller.calibrate import calibrate
    from caller.gemini import format_usage, make_gemini, record_usage, usage_on, usage_path

    settings = load_settings(require=("judge",))
    client = make_gemini(settings)
    path = calibrate(settings, client=client)
    record_usage(usage_path(settings), "calibrate", client.requests)
    print(f"Calibration report written to {path}")
    print(format_usage(client.requests, usage_on(usage_path(settings))))
    return 0


REDACTABLE_GLOBS = (
    "artifacts/transcripts/*.jsonl",
    "artifacts/transcripts/*.md",
    "artifacts/findings/*.json",
    "artifacts/findings/*.md",
    "artifacts/sms/*.json",
    "artifacts/INDEX.md",
    "docs/RECON.md",
)


def cmd_redact(_: argparse.Namespace) -> int:
    """Apply REDACT_TERMS to every committed text artifact written before the terms were set."""
    from caller.guardrails import redact

    settings = load_settings()
    if not settings.redact_terms:
        print("REDACT_TERMS is empty in .env; nothing to redact.")
        return 2
    root = settings.paths.root
    changed = 0
    for pattern in REDACTABLE_GLOBS:
        for path in sorted(root.glob(pattern)):
            text = path.read_text(encoding="utf-8")
            new = redact(text, settings.redact_terms)
            if new != text:
                path.write_text(new, encoding="utf-8")
                changed += 1
                print(f"redacted {path.relative_to(root)}")
    print(f"{changed} file(s) changed.")
    print(f"{_remute_recordings(settings)} recording(s) re-muted.")
    return 0


def _remute_recordings(settings: Settings) -> int:
    """Silence redacted clinic utterances in recordings made before REDACT_TERMS was set.

    Works from the kept WAV in runs/calls/<call>/, so the MP3 is re-encoded once from the source.
    """
    from caller.recorder import export_mp3, mute_spans, redaction_spans
    from caller.transcript import read_jsonl

    done = 0
    for jsonl in sorted(settings.paths.transcripts.glob("*.jsonl")):
        base = jsonl.stem
        call_dir = settings.paths.calls / base
        wav, events_path = call_dir / f"{base}.wav", call_dir / "events.json"
        if not wav.exists() or not events_path.exists():
            continue
        events = json.loads(events_path.read_text(encoding="utf-8"))
        spans = redaction_spans(read_jsonl(jsonl), events)
        if spans and mute_spans(wav, spans):
            export_mp3(wav, settings.paths.recordings / f"{base}.mp3")
            print(f"muted {len(spans)} clinic utterance(s) in {base}.mp3")
            done += 1
    return done


def cmd_recon(_: argparse.Namespace) -> int:
    """No API calls: reuses the saved judge output and cross-call report."""
    from caller.judge import load_cross_call, load_findings
    from caller.recon import write_recon

    settings = load_settings()
    findings = load_findings(settings)
    path = write_recon(settings.paths.recon, findings, load_cross_call(settings))
    if path is None:
        print(
            f"{settings.paths.recon} left as is: no judged calls with stated facts yet, "
            "or it has been edited by hand."
        )
    else:
        print(f"Recon written to {path} from {len(findings)} judged calls")
    return 0


def cmd_list(_: argparse.Namespace) -> int:
    settings = load_settings()
    for s in load_all(settings.paths.scenarios).values():
        voice = "TODO voice" if s.persona.has_placeholder_voice else "voice set"
        probes = ",".join(s.probes) or "-"
        print(f"{s.id:<24} {s.max_duration_s:>4}s  {voice:<10}  probes={probes:<40} {s.title}")
    return 0


def cmd_ledger(_: argparse.Namespace) -> int:
    print(_ledger(load_settings()).summary())
    return 0


def cmd_purge(args: argparse.Namespace) -> int:
    settings = load_settings()
    cutoff = time.time() - args.days * 86400
    removed = 0
    for parent in (settings.paths.calls, settings.paths.dryrun):
        for child in parent.iterdir() if parent.exists() else []:
            if child.stat().st_mtime < cutoff:
                if child.is_dir():
                    shutil.rmtree(child)
                else:
                    child.unlink()
                removed += 1
    print(f"Removed {removed} item(s) older than {args.days} days. Ledger and audit log kept.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="caller", description="Clinic agent voice tester")
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("run", help="place calls (one at a time) and judge them")
    p.add_argument("--scenario", default="all", help="scenario id, comma list, or 'all'")
    p.add_argument("--no-judge", action="store_true", help="skip the judge at the end")
    p.add_argument(
        "--pilot", action="store_true", help="mark these calls as pilot calls in the call record"
    )
    p.add_argument(
        "--external-worker",
        action="store_true",
        help="do not start the worker in-process; use one started with `caller worker start`",
    )
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("worker", help="run the LiveKit worker on its own")
    p.add_argument("mode", nargs="?", default="start", choices=["start", "dev"])
    p.set_defaults(func=cmd_worker)

    p = sub.add_parser("dryrun", help="text-only dry run against a fake front desk")
    p.add_argument("--scenario", default="all")
    p.set_defaults(func=cmd_dryrun)

    p = sub.add_parser("analyze", help="judge calls and write the bug report draft")
    p.add_argument("--call", default="all", help="call number(s) like 3 or 3,7, or 'all'")
    p.set_defaults(func=cmd_analyze)

    sub.add_parser(
        "calibrate", help="judge the dry-run transcripts against the fake clinic's planted flaws"
    ).set_defaults(func=cmd_calibrate)
    sub.add_parser(
        "redact", help="apply REDACT_TERMS from .env to transcripts, findings and recon"
    ).set_defaults(func=cmd_redact)
    sub.add_parser(
        "recon", help="rebuild docs/RECON.md from the facts the agent stated on judged calls"
    ).set_defaults(func=cmd_recon)
    sub.add_parser("list", help="list scenarios").set_defaults(func=cmd_list)
    sub.add_parser("ledger", help="show calls and estimated spend").set_defaults(func=cmd_ledger)

    p = sub.add_parser("purge", help="delete per-call run folders older than N days")
    p.add_argument("--days", type=int, default=14)
    p.set_defaults(func=cmd_purge)
    return parser


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    setup_logging(logging.DEBUG if args.verbose else logging.INFO)
    try:
        code = args.func(args)
    except (ConfigError, GuardrailError, KeyError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        code = 2
    raise SystemExit(code)


if __name__ == "__main__":
    main()
