"""Proves the conftest lockdown: nothing in the test suite can place a call or send an SMS."""

from __future__ import annotations

import socket

import pytest
from conftest import TELEPHONY_BLOCKED
from livekit import api

from caller.dialer import DialOptions, dial_clinic

pytestmark = pytest.mark.unit

OPTS = DialOptions(
    trunk_id="ST_dummy",
    caller_id="+18055550100",
    participant_identity="clinic-agent",
    krisp_enabled=True,
    ringing_timeout_s=5,
    max_call_duration_s=30,
    retries=2,
    backoff_base_s=0.0,
)


async def test_dialer_hits_the_telephony_block() -> None:
    lkapi = api.LiveKitAPI("https://dummy.invalid", "k", "s")
    try:
        with pytest.raises(AssertionError, match=TELEPHONY_BLOCKED):
            await dial_clinic(lkapi, room_name="r", opts=OPTS)
    finally:
        await lkapi.aclose()


async def test_agent_dispatch_is_blocked() -> None:
    lkapi = api.LiveKitAPI("https://dummy.invalid", "k", "s")
    try:
        with pytest.raises(AssertionError, match=TELEPHONY_BLOCKED):
            await lkapi.agent_dispatch.create_dispatch(
                api.CreateAgentDispatchRequest(agent_name="x", room="r", metadata="{}")
            )
    finally:
        await lkapi.aclose()


def test_twilio_client_refuses_calls_and_messages() -> None:
    import twilio.rest

    import caller.sms

    for client_cls in (twilio.rest.Client, caller.sms.Client):
        client = client_cls("ACdummy", "dummy")
        with pytest.raises(AssertionError, match=TELEPHONY_BLOCKED):
            client.calls.create(to="+18055550101", from_="+18055550100", url="http://x")
        with pytest.raises(AssertionError, match=TELEPHONY_BLOCKED):
            client.messages.create(to="+18055550101", from_="+18055550100", body="x")


def test_outbound_network_is_blocked() -> None:
    with pytest.raises(AssertionError, match="network blocked"):
        socket.getaddrinfo("api.twilio.com", 443)
    sock = socket.socket()
    try:
        with pytest.raises(AssertionError, match="network blocked"):
            sock.connect(("93.184.216.34", 443))
    finally:
        sock.close()
