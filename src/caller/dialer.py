"""Agent dispatch and outbound SIP dialing.

The CLI side calls `dispatch_call` to send a job to the worker. The worker side calls
`dial_clinic`, which re-checks the destination guardrail immediately before every
create_sip_participant attempt. The destination is never taken from metadata, config or
arguments: it is always guardrails.ALLOWED_DESTINATION.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass

from google.protobuf.duration_pb2 import Duration
from livekit import api
from pydantic import BaseModel, ConfigDict

from caller.guardrails import ALLOWED_DESTINATION, assert_allowed_destination

log = logging.getLogger(__name__)

DIAL_TIMEOUT_MARGIN_S = 15


class DispatchMetadata(BaseModel):
    """Job metadata sent to the worker. Deliberately has no phone number field."""

    model_config = ConfigDict(extra="forbid")

    scenario_id: str
    call_number: int
    run_id: str
    pilot: bool = False


class DialMetadataError(ValueError):
    """The job metadata was missing or malformed, so the worker will not dial."""


class DialFailed(RuntimeError):
    def __init__(self, message: str, *, attempts: int, sip_status: int | None) -> None:
        super().__init__(message)
        self.attempts = attempts
        self.sip_status = sip_status


@dataclass(frozen=True)
class DialOptions:
    trunk_id: str
    caller_id: str
    participant_identity: str
    krisp_enabled: bool
    ringing_timeout_s: int
    max_call_duration_s: int
    retries: int
    backoff_base_s: float

    @property
    def request_timeout_s(self) -> float:
        """HTTP timeout for the dial request. It must outlast ringing plus SIP setup. The SDK
        only guarantees ringing + 2 s for wait_until_answered, so we pass a wider margin."""
        return float(self.ringing_timeout_s + DIAL_TIMEOUT_MARGIN_S)


@dataclass(frozen=True)
class DialResult:
    info: api.SIPParticipantInfo
    attempts: int


async def ensure_room(lkapi: api.LiveKitAPI, room_name: str) -> None:
    """Create the room up front so the dispatch and the SIP leg land in the same place."""
    await lkapi.room.create_room(
        api.CreateRoomRequest(name=room_name, empty_timeout=60, max_participants=4)
    )


async def dispatch_call(
    lkapi: api.LiveKitAPI, *, agent_name: str, room_name: str, metadata: DispatchMetadata
) -> str:
    """Create an explicit agent dispatch for one scenario. Returns the dispatch ID."""
    await ensure_room(lkapi, room_name)
    dispatch = await lkapi.agent_dispatch.create_dispatch(
        api.CreateAgentDispatchRequest(
            agent_name=agent_name, room=room_name, metadata=metadata.model_dump_json()
        )
    )
    return dispatch.id


def sip_status_of(exc: api.TwirpError) -> int | None:
    """Pull the SIP status code LiveKit attaches to failed create_sip_participant calls."""
    raw = (exc.metadata or {}).get("sip_status_code")
    try:
        return int(raw) if raw is not None else None
    except ValueError:
        return None


def is_retryable_setup_failure(sip_status: int | None) -> bool:
    """Only call setup failures are retried: SIP 408 (timeout) and 5xx (server side)."""
    return sip_status is not None and (sip_status == 408 or 500 <= sip_status <= 599)


async def dial_clinic(lkapi: api.LiveKitAPI, *, room_name: str, opts: DialOptions) -> DialResult:
    """Place the outbound call and wait until it is answered.

    Retries only setup failures, at most `opts.retries` times, with exponential backoff.
    A call that connected is returned immediately and is never redialed.
    """
    attempt = 0
    while True:
        attempt += 1
        # Guardrail runs immediately before every dial attempt, retries included.
        destination = assert_allowed_destination(ALLOWED_DESTINATION)
        request = api.CreateSIPParticipantRequest(
            sip_trunk_id=opts.trunk_id,
            sip_call_to=destination,
            sip_number=opts.caller_id,
            room_name=room_name,
            participant_identity=opts.participant_identity,
            participant_name="Clinic agent",
            krisp_enabled=opts.krisp_enabled,
            wait_until_answered=True,
            play_dialtone=False,
            ringing_timeout=Duration(seconds=opts.ringing_timeout_s),
            # Second safety net behind our own timer: LiveKit ends the SIP leg itself.
            max_call_duration=Duration(seconds=opts.max_call_duration_s),
        )
        try:
            info = await lkapi.sip.create_sip_participant(request, timeout=opts.request_timeout_s)
            log.info("call answered on attempt %d (sip_call_id=%s)", attempt, info.sip_call_id)
            return DialResult(info=info, attempts=attempt)
        except api.TwirpError as exc:
            status = sip_status_of(exc)
            retryable = is_retryable_setup_failure(status)
            log.warning(
                "dial attempt %d failed: sip_status=%s code=%s retryable=%s",
                attempt,
                status,
                exc.code,
                retryable,
            )
            if not retryable or attempt > opts.retries:
                raise DialFailed(
                    f"call setup failed after {attempt} attempt(s): {exc.message}",
                    attempts=attempt,
                    sip_status=status,
                ) from exc
            await asyncio.sleep(opts.backoff_base_s * 2 ** (attempt - 1))
