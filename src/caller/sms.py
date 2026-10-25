"""Pull inbound SMS from Twilio after each call. No webhook server.

Each call gets a background poller that checks every 30 s until 5 minutes after the call
ends, so the next call's cooldown is never blocked. At the end of a run a final sweep
rewrites every call's file with a window that stops at the next call's start, so a text
that arrives late is never credited to two calls.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from pydantic import BaseModel, Field
from twilio.base.exceptions import TwilioException
from twilio.rest import Client

from caller.config import Settings

log = logging.getLogger(__name__)


class SmsMessage(BaseModel):
    sid: str
    from_number: str
    to_number: str
    body: str
    date_sent: str
    direction: str
    status: str


class SmsCapture(BaseModel):
    base_name: str
    caller_id: str
    window_start: str
    window_end: str
    polled_at: str
    final: bool = False
    messages: list[SmsMessage] = Field(default_factory=list)
    note: str = ""


@dataclass(frozen=True)
class SmsWindow:
    base_name: str
    start: datetime
    end: datetime


def _iso(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat(timespec="seconds")


def window_for_call(
    base_name: str,
    started_at: float,
    ended_at: float,
    settings: Settings,
    next_call_started_at: float | None = None,
) -> SmsWindow:
    start = datetime.fromtimestamp(started_at, UTC) - timedelta(
        seconds=settings.sms.lookback_before_call_s
    )
    end = datetime.fromtimestamp(ended_at, UTC) + timedelta(
        seconds=settings.sms.window_after_call_s
    )
    if next_call_started_at is not None:
        end = min(end, datetime.fromtimestamp(next_call_started_at, UTC))
    return SmsWindow(base_name=base_name, start=start, end=end)


def make_client(settings: Settings) -> Client:
    return Client(settings.secrets.twilio_account_sid, settings.secrets.twilio_auth_token)


def fetch_inbound(client: Client, caller_id: str, window: SmsWindow) -> list[SmsMessage]:
    """Inbound messages to our caller ID inside the window, oldest first."""
    # The API filters by date at day granularity, so filter precisely client side.
    records = client.messages.list(
        to=caller_id, date_sent_after=window.start - timedelta(days=1), limit=200
    )
    out: list[SmsMessage] = []
    for m in records:
        sent = m.date_sent
        if sent is None or not str(m.direction or "").startswith("inbound"):
            continue
        if not window.start <= sent <= window.end:
            continue
        out.append(
            SmsMessage(
                sid=m.sid,
                from_number=m.from_ or "",
                to_number=m.to or "",
                body=m.body or "",
                date_sent=_iso(sent),
                direction=str(m.direction),
                status=str(m.status),
            )
        )
    return sorted(out, key=lambda msg: msg.date_sent)


def save_capture(
    path: Path, caller_id: str, window: SmsWindow, messages: list[SmsMessage], *, final: bool
) -> SmsCapture:
    capture = SmsCapture(
        base_name=window.base_name,
        caller_id=caller_id,
        window_start=_iso(window.start),
        window_end=_iso(window.end),
        polled_at=_iso(datetime.now(UTC)),
        final=final,
        messages=messages,
        note=""
        if messages
        else f"No inbound SMS to the caller ID between {_iso(window.start)} "
        f"and {_iso(window.end)}.",
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(capture.model_dump_json(indent=2), encoding="utf-8")
    return capture


def capture_path(settings: Settings, base_name: str) -> Path:
    return settings.paths.sms / f"{base_name}.json"


class SmsPoller(threading.Thread):
    """Background poller for one call. Writes the capture file after every poll."""

    def __init__(self, settings: Settings, window: SmsWindow) -> None:
        super().__init__(name=f"sms-{window.base_name}", daemon=True)
        self.settings = settings
        self.window = window
        self._stop_event = threading.Event()

    def stop(self) -> None:
        self._stop_event.set()

    def run(self) -> None:
        client = make_client(self.settings)
        caller_id = self.settings.secrets.caller_id_number
        path = capture_path(self.settings, self.window.base_name)
        interval = self.settings.sms.poll_interval_s
        while True:
            try:
                messages = fetch_inbound(client, caller_id, self.window)
                save_capture(path, caller_id, self.window, messages, final=False)
            except TwilioException:
                log.warning("SMS poll failed for %s", self.window.base_name, exc_info=True)
            if datetime.now(UTC) >= self.window.end or self._stop_event.wait(interval):
                return


def final_sweep(settings: Settings, windows: list[SmsWindow]) -> dict[str, SmsCapture]:
    """One authoritative pass over every call window. Run after the last window closes."""
    client = make_client(settings)
    caller_id = settings.secrets.caller_id_number
    captures: dict[str, SmsCapture] = {}
    for window in windows:
        try:
            messages = fetch_inbound(client, caller_id, window)
        except TwilioException:
            log.warning("final SMS sweep failed for %s", window.base_name, exc_info=True)
            continue
        captures[window.base_name] = save_capture(
            capture_path(settings, window.base_name), caller_id, window, messages, final=True
        )
    return captures
