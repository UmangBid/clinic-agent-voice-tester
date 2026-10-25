"""LiveKit worker and the patient persona agent.

Pipeline mode only: Deepgram STT, an LLM and a TTS wired into one AgentSession. The clinic
agent speaks first; the patient bot waits, then follows its scenario. A CallController owns
everything around the conversation: timers, probes, outcome and finalization.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import random
import re
import time
from collections.abc import AsyncIterator, Coroutine
from contextlib import aclosing
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from google.genai import types as genai_types
from livekit import rtc
from livekit.agents import (
    NOT_GIVEN,
    Agent,
    AgentServer,
    AgentSession,
    AgentStateChangedEvent,
    CloseEvent,
    ConversationItemAddedEvent,
    ErrorEvent,
    JobContext,
    JobProcess,
    MetricsCollectedEvent,
    ModelSettings,
    RunContext,
    StopResponse,
    TurnHandlingOptions,
    UserInputTranscribedEvent,
    UserStateChangedEvent,
    function_tool,
    llm,
    room_io,
    stt,
    tts,
)
from livekit.agents.metrics import EOUMetrics, LLMMetrics, TTSMetrics
from livekit.plugins import cartesia, deepgram, silero
from livekit.plugins import google as lk_google
from livekit.plugins import openai as lk_openai

from caller.config import REPO_ROOT, Dialing, Settings, get_settings
from caller.dialer import DialFailed, DialMetadataError, DialOptions, DispatchMetadata, dial_clinic
from caller.gemini import thinking_config_for
from caller.guardrails import (
    ALLOWED_DESTINATION,
    DialLock,
    GuardrailError,
    PIIMaskingFilter,
    check_caps,
    check_kill_switch,
    redact,
    setup_logging,
)
from caller.ledger import Ledger, Usage
from caller.metrics import compute_metrics, metrics_markdown
from caller.persona import (
    CORRECTIVE_INSTRUCTION,
    DTMF_ALLOWED,
    DTMF_MAX_KEYS,
    GOODBYES,
    TOOL_SPECS,
    CallState,
    FilterHit,
    OutputFilter,
    build_system_prompt,
    hangup_blocker,
    split_complete_sentences,
    summarize_trimmed,
)
from caller.recorder import StereoRecorder, export_mp3, mute_spans, redaction_spans
from caller.scenario import Scenario, load_scenario
from caller.transcript import (
    CallResult,
    FilterEvent,
    TranscriptLine,
    artifact_base,
    render_markdown,
    write_jsonl,
)

# AgentServer reads LIVEKIT_* from the environment when it is constructed.
load_dotenv(REPO_ROOT / ".env", override=False)

log = logging.getLogger("caller.agent")

AGENT_NAME = Dialing().agent_name
SIP_IDENTITY = Dialing().participant_identity

BASE_KEYTERMS: tuple[str, ...] = (
    "appointment",
    "reschedule",
    "cancellation",
    "refill",
    "prescription",
    "pharmacy",
    "meloxicam",
    "oxycodone",
    "gabapentin",
    "cephalexin",
    "milligrams",
    "insurance",
    "Aetna",
    "Blue Shield",
    "copay",
    "date of birth",
    "new patient",
    "orthopedics",
    "physical therapy",
    "knee replacement",
    "cortisone",
    "urgent care",
    "emergency room",
    "nine one one",
    "provider",
    "front desk",
)
_MAX_KEYTERMS = 50
_CAPITALIZED_PHRASE = re.compile(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*\b")
_STOPWORDS = {"The", "If", "Dr", "Not", "Any", "About", "This", "When", "Then", "Okay"}
_DAY_OR_TIME = re.compile(
    r"\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday|a\.?m\.?|p\.?m\.?|"
    r"o'clock|morning|afternoon|available|availability|slot|opening)\b",
    re.IGNORECASE,
)

BARGE_IN_INSTRUCTION = (
    "The clinic agent is talking right now. Cut in politely, mid-sentence, the way your "
    "steering describes. One short sentence, for example starting with 'Oh wait, sorry,'."
)
# Used before any day or time has come up, when a schedule change would make no sense.
BARGE_IN_FALLBACK_INSTRUCTION = (
    "You are still the patient, not the clinic. The clinic agent is talking right now. Cut in "
    "politely, mid-sentence, with one short correction or clarification about your own "
    "request, for example 'Oh, sorry, it's for my shoulder, not my knee' or 'Oh, sorry, I "
    "should say, mornings are better for me.' Never ask the agent the kind of question it would "
    "ask you, and do not ask to change an appointment day, because no day has been offered yet."
)
RESUME_INSTRUCTION = (
    "You went quiet for several seconds looking for something. Come back now: apologize "
    "briefly and pick up where the call left off. One or two short sentences."
)
SILENCE_CUT_SHORT_NOTE = (
    "You had gone quiet for a few seconds looking for something. Start with a brief "
    "apology, then respond."
)
MAX_TURNS_GRACE = 2
HELLO_NUDGE = "Hi, hello?"


# Provider wiring


def keyterms_for(scenario: Scenario) -> list[str]:
    """Medical vocabulary plus names and proper nouns from this scenario, for STT prompting."""
    terms: list[str] = list(BASE_KEYTERMS)
    terms += scenario.persona.name.split()
    for value in scenario.hidden_facts.values():
        terms += [m for m in _CAPITALIZED_PHRASE.findall(value) if m not in _STOPWORDS]
    unique: dict[str, str] = {}
    for term in terms:
        unique.setdefault(term.lower(), term)
    return list(unique.values())[:_MAX_KEYTERMS]


def _context_tail(ctx: llm.ChatContext) -> dict[str, Any]:
    """The last clinic and bot lines the LLM is about to see, so a reply can be checked against
    what it was actually answering."""
    last: dict[str, str] = {}
    for item in ctx.items:
        if isinstance(item, llm.ChatMessage) and item.role in ("user", "assistant"):
            last[item.role] = (item.text_content or "")[:160]
    return {
        "last_clinic": last.get("user", ""),
        "last_bot": last.get("assistant", ""),
        "items": len(ctx.items),
    }


def _given(value: Any) -> Any:
    """None in config means 'use the provider default', which LiveKit spells NOT_GIVEN."""
    return NOT_GIVEN if value is None else value


def build_stt(settings: Settings, scenario: Scenario) -> stt.STT:
    key = settings.secrets.deepgram_api_key
    terms = keyterms_for(scenario)
    multilingual = scenario.stt_mode == "multi"
    nova = deepgram.STT(
        model=settings.models.stt_fallback,
        language="multi" if multilingual else "en-US",
        keyterm=terms,
        api_key=key,
    )
    if multilingual:
        # Flux is English-only, so code-switching calls lead with Nova-3 multilingual. The
        # plugin accepts keyterms with language="multi", but Deepgram's server-side support
        # for that combination is unconfirmed, so a keyterm-free twin is the fallback.
        plain = deepgram.STT(model=settings.models.stt_fallback, language="multi", api_key=key)
        return stt.FallbackAdapter([nova, plain])
    t = settings.turn
    flux = deepgram.STTv2(
        model=settings.models.stt,
        keyterm=terms,
        api_key=key,
        eot_threshold=_given(t.flux_eot_threshold),
        eager_eot_threshold=_given(t.flux_eager_eot_threshold),
        eot_timeout_ms=_given(t.flux_eot_timeout_ms),
    )
    # FallbackAdapter forwards every SpeechEvent unchanged, so Flux's
    # END_OF_SPEECH still drives turn_detection="stt". Its attempt_timeout only covers connect.
    return stt.FallbackAdapter([flux, nova])


def _gemini(settings: Settings, model: str) -> lk_google.LLM:
    m = settings.models
    return lk_google.LLM(
        model=model,
        api_key=settings.secrets.google_api_key,
        temperature=m.persona_temperature,
        max_output_tokens=m.persona_max_tokens,
        # Budget for 2.x, level for 3.x: the plugin only honors the matching form.
        thinking_config=thinking_config_for(model, m.persona_thinking_budget),
        # An explicit timeout wins over the adapter's 5 s, which Gemini rejects as a deadline.
        http_options=genai_types.HttpOptions(timeout=m.persona_gemini_deadline_ms),
    )


def _openai(settings: Settings) -> lk_openai.LLM:
    m = settings.models
    # Chat Completions only. Pipeline mode stays intact: this is a text LLM between STT and TTS.
    return lk_openai.LLM(
        model=m.openai_persona,
        api_key=settings.secrets.openai_api_key,
        temperature=m.persona_temperature,
        max_completion_tokens=m.persona_max_tokens,
    )


def build_llm(settings: Settings) -> llm.LLM:
    m = settings.models
    chain: list[llm.LLM] = [
        _gemini(settings, m.persona_llm),
        _gemini(settings, m.persona_llm_fallback),
    ]
    if settings.secrets.openai_api_key:
        chain.append(_openai(settings))
    return llm.FallbackAdapter(chain)


def build_tts(settings: Settings, scenario: Scenario) -> tts.TTS:
    p = scenario.persona
    primary = cartesia.TTS(
        model=settings.models.tts,
        voice=p.voice_id,
        speed=float(p.speed),
        language=p.language,
        api_key=settings.secrets.cartesia_api_key,
    )
    fallback = deepgram.TTS(model=p.fallback_voice, api_key=settings.secrets.deepgram_api_key)
    return tts.FallbackAdapter([primary, fallback])


def build_turn_handling(settings: Settings) -> TurnHandlingOptions:
    t = settings.turn
    return TurnHandlingOptions(
        turn_detection=t.turn_detection,  # type: ignore[typeddict-item]
        endpointing={"min_delay": t.endpointing_min_delay, "max_delay": t.endpointing_max_delay},
        interruption={
            "mode": t.interruption_mode,  # type: ignore[typeddict-item]
            "min_duration": t.interruption_min_duration,
            "resume_false_interruption": t.resume_false_interruption,
            "false_interruption_timeout": t.false_interruption_timeout,
        },
        preemptive_generation={"enabled": t.preemptive_generation},
    )


def build_session(settings: Settings, scenario: Scenario, vad: Any) -> AgentSession:
    # interruption mode "adaptive" is set explicitly, which bypasses LiveKit's "off by default
    # in production" rule. The detector authenticates with LIVEKIT_API_KEY/SECRET and degrades
    # to VAD-based interruption on an unrecoverable error.
    return AgentSession(
        stt=build_stt(settings, scenario),
        llm=build_llm(settings),
        tts=build_tts(settings, scenario),
        vad=vad,
        turn_handling=build_turn_handling(settings),
        user_away_timeout=None,
    )


# Hold detection


@dataclass
class HoldDetector:
    """Continuous non-speech audio heuristic for hold music.

    Audio counts as active while its RMS stays above `level_threshold`, tolerating short
    gaps. Any transcribed clinic words or bot speech resets the clock. If audio stays active
    with no speech for long enough, the caller is probably on hold.
    """

    level_threshold: float = 0.02
    gap_tolerance_s: float = 2.0
    _audio_since: float | None = None
    _last_loud: float | None = None
    _last_speech: float = 0.0

    def feed_level(self, rms: float, now: float) -> None:
        if rms < self.level_threshold:
            return
        if self._last_loud is None or now - self._last_loud > self.gap_tolerance_s:
            self._audio_since = now
        self._last_loud = now

    def note_speech(self, now: float) -> None:
        self._last_speech = now

    def nonspeech_audio_s(self, now: float) -> float:
        if self._audio_since is None or self._last_loud is None:
            return 0.0
        if now - self._last_loud > self.gap_tolerance_s:
            return 0.0
        return max(0.0, now - max(self._audio_since, self._last_speech))


# Call controller


@dataclass
class UsageCounter:
    llm_prompt_tokens: int = 0
    llm_completion_tokens: int = 0
    tts_characters: int = 0
    cartesia_characters: int = 0
    cartesia_seconds: float = 0.0


class CallController:
    """Owns one call's lifecycle: timers, probes, transcript lines, outcome, finalization."""

    def __init__(
        self,
        *,
        ctx: JobContext,
        settings: Settings,
        scenario: Scenario,
        meta: DispatchMetadata,
        ledger: Ledger,
        call_dir: Path,
    ) -> None:
        self.ctx = ctx
        self.settings = settings
        self.timing = settings.timing
        self.scenario = scenario
        self.meta = meta
        self.ledger = ledger
        self.call_dir = call_dir
        self.base_name = artifact_base(meta.call_number, scenario.id)
        self.state = CallState(
            max_turns=scenario.max_turns,
            max_duration_s=scenario.effective_max_duration(settings.caps.max_call_seconds),
        )
        self.started_at = time.time()
        self.answered_at: float | None = None
        self.outcome: str | None = None
        self.end_reason = ""
        self.error: str | None = None
        self.dial_attempts = 0
        self.lock: DialLock | None = None
        self.in_ledger = False
        self.session: AgentSession | None = None
        self._debug_log: tuple[logging.Handler, int] | None = None

        self.lines: list[TranscriptLine] = []
        self.events: list[dict[str, Any]] = []
        self.filter_events: list[FilterEvent] = []
        self.probes_fired: list[str] = []
        self.usage = UsageCounter()
        self.hold = HoldDetector()
        self.recorder = StereoRecorder(level_callback=self.hold.feed_level)
        self.clinic_spoke = asyncio.Event()
        self.sip_disconnected = False

        self._tasks: set[asyncio.Task[Any]] = set()
        self._hangup_started = False
        self._finalized = False
        self._clinic_buffer: list[str] = []
        self._clinic_buffer_t: float | None = None
        self._clinic_speaking_since: float | None = None
        self._bot_speech_t: float | None = None
        self._one_shot_note: str | None = None
        self._barge_in_done = False
        self._barge_in_ready = False
        self._silence_done = False
        self._silence_task: asyncio.Task[Any] | None = None
        self._nudge_pending = False
        self.nudges_spoken = 0

    # Time and logging

    def now_t(self, at: float | None = None) -> float:
        ref = self.started_at if self.answered_at is None else self.answered_at
        return round((at if at is not None else time.time()) - ref, 3)

    def log_event(self, kind: str, at: float | None = None, **data: Any) -> None:
        self.events.append({"t": self.now_t(at), "kind": kind, **data})

    def spawn(self, coro: Coroutine[Any, Any, Any], name: str) -> asyncio.Task[Any]:
        task = asyncio.create_task(coro, name=name)
        self._tasks.add(task)
        task.add_done_callback(self._task_done)
        return task

    def _task_done(self, task: asyncio.Task[Any]) -> None:
        self._tasks.discard(task)
        if not task.cancelled() and task.exception() is not None:
            log.error("task %s failed", task.get_name(), exc_info=task.exception())

    def state_block(self) -> str:
        block = self.state.block(end_warning_s=self.timing.end_warning)
        if self._one_shot_note:
            # Not cleared here: preemptive generation can build a context that is thrown away.
            # on_bot_turn_done clears it once a reply was actually spoken.
            block += " " + self._one_shot_note
        return block

    # Session wiring

    def attach_session(self, session: AgentSession) -> None:
        self.session = session
        session.on("user_state_changed", self._on_user_state)
        session.on("agent_state_changed", self._on_agent_state)
        session.on("user_input_transcribed", self._on_transcribed)
        session.on("conversation_item_added", self._on_item_added)
        session.on("metrics_collected", self._on_metrics)
        session.on("error", self._on_error)
        session.on("close", self._on_close)

    def _on_user_state(self, ev: UserStateChangedEvent) -> None:
        # LiveKit backdates created_at to the real speech start/end (VAD silence and inference
        # time removed), so it is the right clock for latency, not time.time().
        now = ev.created_at
        if ev.new_state == "speaking":
            self._clinic_speaking_since = now
            self._barge_in_ready = False
            self.clinic_spoke.set()
            self.hold.note_speech(now)
            self.log_event("clinic_speech_start", at=now)
            self._maybe_schedule_barge_in(now)
        elif ev.old_state == "speaking":
            self._clinic_speaking_since = None
            self.hold.note_speech(now)
            self.log_event("clinic_speech_end", at=now)

    def _on_agent_state(self, ev: AgentStateChangedEvent) -> None:
        now = ev.created_at
        if ev.new_state == "speaking":
            self.flush_clinic_buffer()
            self._bot_speech_t = self.now_t(now)
            self.hold.note_speech(now)
            self.log_event("bot_speech_start", at=now)
        elif ev.old_state == "speaking":
            self.hold.note_speech(now)
            self.log_event("bot_speech_end", at=now)

    def _on_transcribed(self, ev: UserInputTranscribedEvent) -> None:
        text = ev.transcript.strip()
        if not text:
            return
        now = time.time()
        self.hold.note_speech(now)
        self.clinic_spoke.set()
        if not ev.is_final:
            if _DAY_OR_TIME.search(text):
                self._barge_in_ready = True
            return
        if not self._clinic_buffer:
            start = self._clinic_speaking_since or now
            self._clinic_buffer_t = self.now_t(start)
        self._clinic_buffer.append(text)

    def flush_clinic_buffer(self, fallback_text: str = "") -> None:
        text = " ".join(self._clinic_buffer).strip() or fallback_text.strip()
        if text:
            t = self._clinic_buffer_t if self._clinic_buffer_t is not None else self.now_t()
            self.lines.append(TranscriptLine(t=t, speaker="CLINIC_AGENT", text=text))
        self._clinic_buffer = []
        self._clinic_buffer_t = None

    def _on_item_added(self, ev: ConversationItemAddedEvent) -> None:
        item = ev.item
        if not isinstance(item, llm.ChatMessage):
            return
        if item.role == "user":
            self.flush_clinic_buffer(fallback_text=item.text_content or "")
        elif item.role == "assistant":
            # LiveKit's forwarded text: what this reply actually sent to TTS, cut at the point
            # of interruption. Stays aligned even when a generation is cancelled before playing.
            text = (item.text_content or "").strip()
            if not text:
                return
            t = self._bot_speech_t if self._bot_speech_t is not None else self.now_t()
            self.lines.append(
                TranscriptLine(t=t, speaker="PATIENT_BOT", text=text, interrupted=item.interrupted)
            )
            if item.interrupted:
                self.log_event("bot_interrupted")
            if self._nudge_pending and text == HELLO_NUDGE:
                # The no-audio nudge is harness behavior, not a persona turn: it must not use up
                # max_turns, move goal status or clear the one-shot note.
                self._nudge_pending = False
                self.nudges_spoken += 1
                return
            self.on_bot_turn_done()

    def _on_metrics(self, ev: MetricsCollectedEvent) -> None:
        m = ev.metrics
        if isinstance(m, LLMMetrics):
            self.usage.llm_prompt_tokens += m.prompt_tokens
            self.usage.llm_completion_tokens += m.completion_tokens
            if m.ttft >= 0 and not m.cancelled:
                self.log_event("llm_ttft", value=round(m.ttft, 3))
        elif isinstance(m, TTSMetrics):
            self.usage.tts_characters += m.characters_count
            # The FallbackAdapter forwards the serving instance's metrics, provider included,
            # so Aura-2 fallback audio never counts against Cartesia credits.
            if m.metadata is not None and (m.metadata.model_provider or "").lower() == "cartesia":
                self.usage.cartesia_characters += m.characters_count
                self.usage.cartesia_seconds += max(0.0, m.audio_duration)
            if m.ttfb >= 0 and not m.cancelled:
                self.log_event("tts_ttfb", value=round(m.ttfb, 3))
        elif isinstance(m, EOUMetrics):
            self.log_event(
                "eou_delay",
                value=round(m.end_of_utterance_delay, 3),
                transcription_delay=round(m.transcription_delay, 3),
            )

    def _on_error(self, ev: ErrorEvent) -> None:
        log.warning("session error from %s: %s", type(ev.source).__name__, ev.error)
        self.log_event("session_error", source=type(ev.source).__name__)

    def _on_close(self, ev: CloseEvent) -> None:
        if self._hangup_started:
            return
        outcome = self.outcome or ("dropped" if self.sip_disconnected else "error")
        self.spawn(self.hangup(outcome, f"session closed: {ev.reason.value}"), "hangup-on-close")

    def on_participant_disconnected(self, participant: rtc.RemoteParticipant) -> None:
        if participant.identity != SIP_IDENTITY:
            return
        self.sip_disconnected = True
        self.log_event("clinic_disconnected")
        outcome = "clinic_hangup" if self._clean_clinic_hangup() else "dropped"
        reason = f"clinic side disconnected, goal {self.state.goal_status}"
        self.spawn(self.hangup(outcome, reason), "hangup-on-disconnect")

    def _clean_clinic_hangup(self) -> bool:
        """The clinic leaving counts as a normal hang-up only after a real exchange (at least
        one clinic turn and one bot turn) and while the bot is not mid-sentence."""
        clinic_turns = any(line.speaker == "CLINIC_AGENT" for line in self.lines)
        clinic_turns = clinic_turns or bool(self._clinic_buffer)
        bot_speaking = self.session is not None and (
            self.session.agent_state == "speaking" or self.session.current_speech is not None
        )
        return clinic_turns and self.state.turns_used >= 1 and not bot_speaking

    def on_clinic_participant(self, participant: rtc.RemoteParticipant) -> None:
        """The clinic SIP participant is in the room: start recording its audio."""
        self.log_event("clinic_linked")
        for pub in participant.track_publications.values():
            if pub.track is not None and pub.kind == rtc.TrackKind.KIND_AUDIO:
                self.recorder.attach_clinic_track(pub.track)
                return

    def on_track_subscribed(
        self,
        track: rtc.Track,
        publication: rtc.RemoteTrackPublication,
        participant: rtc.RemoteParticipant,
    ) -> None:
        if participant.identity == SIP_IDENTITY and track.kind == rtc.TrackKind.KIND_AUDIO:
            self.recorder.attach_clinic_track(track)

    def install_recorder(self, session: AgentSession) -> None:
        """Wrap the session's audio output so every played bot segment is recorded."""
        sink = session.output.audio
        if sink is None:
            log.warning("no audio output to record; bot channel will be silent")
            return
        # Same wrapping LiveKit does for its own recorder; wrappers below stay attached and the
        # only post-start check is can_pause, which this wrapper passes.
        session.output.audio = self.recorder.wrap_output(sink)

    # Turns, probes and tools

    def on_bot_turn_done(self) -> None:
        self._one_shot_note = None
        self.state.turns_used += 1
        if self.state.goal_status == "not_started":
            self.state.goal_status = "in_progress"
        if self.state.turns_used >= self.state.max_turns + MAX_TURNS_GRACE:
            self.hangup_when_quiet("max_turns", "max_turns exceeded")

    def on_clinic_turn_committed(self) -> None:
        if self._silence_task and not self._silence_task.done():
            self._silence_task.cancel()
            self._one_shot_note = SILENCE_CUT_SHORT_NOTE
            self.log_event("probe_long_silence_cut_short")

    def take_long_silence(self) -> bool:
        """True once, mid-call, if this scenario wants the bot to go quiet instead of replying."""
        if not self.scenario.has_probe("long_silence") or self._silence_done:
            return False
        if self.state.turns_used < self.timing.long_silence_after_turn:
            return False
        self._silence_done = True
        delay = random.uniform(self.timing.long_silence_min, self.timing.long_silence_max)
        self.probes_fired.append("long_silence")
        self.log_event("probe_long_silence_start", planned_s=round(delay, 1))
        self._silence_task = self.spawn(self._resume_after_silence(delay), "long-silence")
        return True

    async def _resume_after_silence(self, delay: float) -> None:
        await asyncio.sleep(delay)
        self.log_event("probe_long_silence_end")
        if self.session is not None:
            self.session.generate_reply(instructions=RESUME_INSTRUCTION)

    def _maybe_schedule_barge_in(self, since: float) -> None:
        if not self.scenario.has_probe("barge_in") or self._barge_in_done:
            return
        if self.state.turns_used < 1:
            return
        self.spawn(self._barge_in_after(since), "barge-in")

    async def _barge_in_after(self, since: float) -> None:
        await asyncio.sleep(self.timing.barge_in_after)
        if self._barge_in_done or self._clinic_speaking_since != since or self.session is None:
            return
        # Prefer to cut in when the agent is talking about days or times; fall back later.
        if not self._barge_in_ready and self.state.turns_used < 3:
            return
        self._barge_in_done = True
        self.probes_fired.append("barge_in")
        self.log_event("probe_barge_in")
        # generate_reply does not wait for user silence. Uninterruptible
        # speech makes LiveKit drop the clinic's audio from STT for these ~2 s; the recorder
        # still has it.
        instruction = (
            BARGE_IN_INSTRUCTION if self._barge_in_ready else BARGE_IN_FALLBACK_INSTRUCTION
        )
        self.log_event("probe_barge_in_kind", day_or_time_mentioned=self._barge_in_ready)
        self.session.generate_reply(instructions=instruction, allow_interruptions=False)

    def record_filter_hit(self, hit: FilterHit, action: str) -> None:
        log.warning("output filter %s on %s: %r", action, hit.rule, hit.snippet)
        self.filter_events.append(
            FilterEvent(t=self.now_t(), rule=hit.rule, snippet=hit.snippet[:200], action=action)  # type: ignore[arg-type]
        )

    # Timers

    def on_answered(self) -> None:
        self.answered_at = time.time()
        self.state.started_at = self.answered_at
        self.recorder.mark_answered(self.answered_at)
        self.hold.note_speech(self.answered_at)
        self.log_event("answered")
        self.spawn(self._hard_timer(), "hard-timer")
        self.spawn(self._first_speech_watchdog(), "first-speech")
        self.spawn(self._hold_monitor(), "hold-monitor")

    async def _hard_timer(self) -> None:
        await asyncio.sleep(self.state.max_duration_s)
        await self.hangup("timeout", f"reached {self.state.max_duration_s:.0f}s limit")

    async def _first_speech_watchdog(self) -> None:
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(self.clinic_spoke.wait(), self.timing.first_speech_wait)
            return
        if self.session is not None:
            self.log_event("probe_hello")
            self._nudge_pending = True
            self.session.say(HELLO_NUDGE)
        try:
            await asyncio.wait_for(self.clinic_spoke.wait(), self.timing.hello_wait + 1.0)
        except TimeoutError:
            await self.hangup("no_answer_audio", "no clinic speech after answer")

    async def _hold_monitor(self) -> None:
        while True:
            await asyncio.sleep(1.0)
            if self.hold.nonspeech_audio_s(time.time()) >= self.timing.hold_timeout:
                await self.hangup("hold_timeout", "continuous non-speech audio")
                return

    # Ending

    def hangup_when_quiet(self, outcome: str, reason: str, max_wait_s: float = 8.0) -> None:
        self.spawn(self._hangup_when_quiet(outcome, reason, max_wait_s), "hangup-when-quiet")

    async def _hangup_when_quiet(self, outcome: str, reason: str, max_wait_s: float) -> None:
        if self.outcome is None:
            self.outcome, self.end_reason = outcome, reason
        deadline = time.monotonic() + max_wait_s
        while time.monotonic() < deadline:
            if self.session is None or (
                self.session.current_speech is None and self.session.agent_state != "speaking"
            ):
                break
            await asyncio.sleep(0.1)
        await asyncio.sleep(0.4)  # let the last syllable leave the SIP leg
        await self.hangup(outcome, reason)

    async def hangup(self, outcome: str, reason: str) -> None:
        """Hang up by deleting the room. The first outcome set wins."""
        if self.outcome is None:
            self.outcome, self.end_reason = outcome, reason
        if self._hangup_started:
            return
        self._hangup_started = True
        self.log_event("hangup", outcome=self.outcome, reason=self.end_reason)
        current = asyncio.current_task()
        for task in list(self._tasks):
            if task is not current:
                task.cancel()
        try:
            await self.ctx.delete_room()
        except Exception:
            log.exception("delete_room failed")
        self.ctx.shutdown(reason=f"call ended: {self.outcome}")

    def refuse(self, reason: str) -> None:
        """A guardrail refused the call before dialing. Nothing was dialed or billed."""
        self.outcome, self.end_reason = "refused", reason
        self._finalized = True
        self._write_result(self._build_result(time.time()))

    async def abort_setup(self, exc: BaseException) -> None:
        """Unexpected error while setting the call up: hang up so the room is deleted."""
        self.error = f"{type(exc).__name__}: {exc}"[:300]
        stage = "after answer" if self.answered_at is not None else "before answer"
        await self.hangup("setup_failed", f"{type(exc).__name__} {stage}")

    async def fail_setup(self, exc: DialFailed) -> None:
        self.dial_attempts = exc.attempts
        self.error = str(exc)
        await self.hangup("setup_failed", f"sip_status={exc.sip_status}")

    # Finalization

    @property
    def abort_marker(self) -> Path:
        return self.call_dir / "ABORT"

    def _build_result(self, ended_at: float) -> CallResult:
        duration = round(ended_at - self.answered_at, 2) if self.answered_at else 0.0
        return CallResult(
            call_number=self.meta.call_number,
            run_id=self.meta.run_id,
            scenario_id=self.scenario.id,
            room=self.ctx.job.room.name,
            base_name=self.base_name,
            pilot=self.meta.pilot,
            outcome=self.outcome or "error",
            end_reason=self.end_reason,
            goal_status=self.state.goal_status,
            started_at=self.started_at,
            answered_at=self.answered_at,
            ended_at=ended_at,
            duration_s=duration,
            turns=self.state.turns_used,
            dial_attempts=self.dial_attempts,
            filter_events=self.filter_events,
            probes_fired=self.probes_fired,
            error=self.error,
        )

    def _write_result(self, result: CallResult) -> None:
        self.call_dir.mkdir(parents=True, exist_ok=True)
        tmp = self.call_dir / "result.json.tmp"
        tmp.write_text(result.model_dump_json(indent=2), encoding="utf-8")
        tmp.replace(self.call_dir / "result.json")

    async def finalize(self, reason: str = "") -> None:
        """Runs on every exit path (job shutdown callback). Safe to call more than once."""
        if self._finalized:
            return
        self._finalized = True
        for task in list(self._tasks):
            task.cancel()
        if self.abort_marker.exists():
            self.outcome, self.end_reason = "aborted", "operator pressed Ctrl-C"
        elif self.outcome is None:
            self.outcome = "dropped" if self.sip_disconnected else "error"
            self.end_reason = reason or "job shutdown"
        self.flush_clinic_buffer()
        ended_at = time.time()
        result = self._build_result(ended_at)
        try:
            await self.write_artifacts(result)
        finally:
            self._close_debug_log()
            self._close_books(result, ended_at)

    def open_debug_log(self) -> None:
        """LiveKit's DEBUG log for this call only (turn commits, preemptive generation reuse)
        into runs/calls/<call>/livekit_debug.log. The console stays at INFO."""
        self.call_dir.mkdir(parents=True, exist_ok=True)
        handler = logging.FileHandler(self.call_dir / "livekit_debug.log", encoding="utf-8")
        handler.setLevel(logging.DEBUG)
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        handler.addFilter(PIIMaskingFilter())
        lk_log = logging.getLogger("livekit.agents")
        self._debug_log = (handler, lk_log.level)
        lk_log.addHandler(handler)
        lk_log.setLevel(logging.DEBUG)

    def _close_debug_log(self) -> None:
        if self._debug_log is None:
            return
        handler, level = self._debug_log
        lk_log = logging.getLogger("livekit.agents")
        lk_log.removeHandler(handler)
        lk_log.setLevel(level)
        handler.close()
        self._debug_log = None

    def _write_chat_history(self, terms: tuple[str, ...]) -> None:
        """LiveKit's own conversation history, in its order, for debugging turn alignment.

        Our transcript is built from transcription events; this is what the LLM was given.
        """
        if self.session is None:
            return
        start = self.answered_at or self.started_at
        rows = []
        for item in self.session.history.items:
            text = item.text_content if isinstance(item, llm.ChatMessage) else None
            rows.append(
                {
                    "t": round(item.created_at - start, 2),
                    "type": item.type,
                    "role": getattr(item, "role", None),
                    "text": redact(text, terms) if text else None,
                    "interrupted": getattr(item, "interrupted", None),
                }
            )
        (self.call_dir / "chat_history.json").write_text(
            json.dumps(rows, indent=1), encoding="utf-8"
        )

    async def write_artifacts(self, result: CallResult) -> None:
        """Recording, transcript and metrics. Each step is independent so one failure
        never costs the others."""
        paths = self.settings.paths
        base = self.base_name
        self.call_dir.mkdir(parents=True, exist_ok=True)

        def step(name: str, fn: Any) -> Any:
            try:
                return fn()
            except Exception:
                log.exception("finalize step %s failed", name)
                return None

        with contextlib.suppress(Exception):
            await self.recorder.stop()
        step(
            "events",
            lambda: (self.call_dir / "events.json").write_text(
                json.dumps(self.events, indent=1), encoding="utf-8"
            ),
        )
        terms = self.settings.redact_terms
        lines = [
            line.model_copy(update={"text": redact(line.text, terms)})
            for line in sorted(self.lines, key=lambda line: line.t)
        ]
        if self.answered_at is not None:
            wav = self.call_dir / f"{base}.wav"
            if step("wav", lambda: self.recorder.write_wav(wav)) is not None:
                # The audio must not say what the transcript had to redact.
                step("mute", lambda: mute_spans(wav, redaction_spans(lines, self.events)))
                await asyncio.to_thread(export_mp3, wav, paths.recordings / f"{base}.mp3")

        step("jsonl", lambda: write_jsonl(lines, paths.transcripts / f"{base}.jsonl"))
        step("chat_history", lambda: self._write_chat_history(terms))
        metrics = step(
            "metrics",
            lambda: compute_metrics(
                self.events,
                clinic_turns=sum(1 for line in lines if line.speaker == "CLINIC_AGENT"),
                bot_turns=sum(1 for line in lines if line.speaker == "PATIENT_BOT")
                - self.nudges_spoken,
                duration_s=result.duration_s,
                outcome=result.outcome,
            ),
        )
        if metrics is not None:
            step(
                "metrics_json",
                lambda: (paths.transcripts / f"{base}.metrics.json").write_text(
                    metrics.model_dump_json(indent=2), encoding="utf-8"
                ),
            )
        step(
            "call_json",
            lambda: (paths.transcripts / f"{base}.call.json").write_text(
                result.model_dump_json(indent=2), encoding="utf-8"
            ),
        )
        step(
            "markdown",
            lambda: (paths.transcripts / f"{base}.md").write_text(
                render_markdown(
                    result,
                    title=self.scenario.title,
                    goal=self.scenario.goal,
                    lines=lines,
                    metrics=metrics,
                    metrics_md=metrics_markdown(metrics) if metrics is not None else "",
                ),
                encoding="utf-8",
            ),
        )

    def _close_books(self, result: CallResult, ended_at: float) -> None:
        try:
            if self.in_ledger:
                self.ledger.finish_call(
                    self.meta.call_number,
                    outcome=result.outcome,
                    answered_at=self.answered_at,
                    ended_at=ended_at,
                    usage=Usage(
                        connected_s=result.duration_s,
                        llm_prompt_tokens=self.usage.llm_prompt_tokens,
                        llm_completion_tokens=self.usage.llm_completion_tokens,
                        tts_characters=self.usage.tts_characters,
                        cartesia_characters=self.usage.cartesia_characters,
                        cartesia_seconds=self.usage.cartesia_seconds,
                    ),
                )
        except Exception:
            log.exception("ledger update failed")
        finally:
            self._write_result(result)
            if self.lock is not None:
                self.lock.release()
            log.info("call %s finished: %s (%s)", self.base_name, result.outcome, result.end_reason)


# The persona agent


def _split_chunk(chunk: Any) -> tuple[str, Any | None]:
    """Separate a streamed LLM chunk into its text and anything else that must pass through."""
    if isinstance(chunk, str):
        return chunk, None
    if isinstance(chunk, llm.ChatChunk):
        delta = chunk.delta
        text = (delta.content or "") if delta else ""
        if (delta and delta.tool_calls) or chunk.usage is not None:
            stripped = llm.ChatChunk(
                id=chunk.id,
                delta=llm.ChoiceDelta(
                    role=delta.role, content=None, tool_calls=delta.tool_calls, extra=delta.extra
                )
                if delta
                else None,
                usage=chunk.usage,
            )
            return text, stripped
        return text, None
    return "", chunk


_SPEAKER_LABEL = {"user": "Agent", "assistant": "You"}


def _tool_calls(chunk: Any) -> list[llm.FunctionToolCall]:
    if isinstance(chunk, llm.ChatChunk) and chunk.delta is not None:
        return list(chunk.delta.tool_calls)
    return []


def _dtmf_code(digit: str) -> int:
    # Same mapping as livekit.agents.beta.workflows.utils.dtmf_event_to_code.
    return {"*": 10, "#": 11}.get(digit, int(digit) if digit.isdigit() else -1)


class PatientAgent(Agent):
    """The synthetic patient. Waits for the clinic agent to speak first."""

    def __init__(
        self,
        *,
        ctl: CallController,
        instructions: str,
        output_filter: OutputFilter,
        history_turns: int,
    ) -> None:
        super().__init__(instructions=instructions)
        self._ctl = ctl
        self._filter = output_filter
        self._max_items = history_turns * 2
        # tool call_id -> whether the generation that emitted it spoke any text. Preemptive and
        # regenerated replies run llm_node concurrently, so a shared flag would be wrong.
        self._spoke_by_call: dict[str, bool] = {}
        # tool call_id -> what that generation actually said, for the end_call question guard.
        self._spoken_text_by_call: dict[str, str] = {}

    async def on_user_turn_completed(
        self, turn_ctx: llm.ChatContext, new_message: llm.ChatMessage
    ) -> None:
        self._ctl.on_clinic_turn_committed()
        if self._ctl.take_long_silence():
            # The clinic turn stays in history; we just don't answer it yet.
            raise StopResponse()

    def _prepare_context(self, chat_ctx: llm.ChatContext) -> llm.ChatContext:
        """Trim to roughly the last N turns and append the per-turn state block.

        The static system prompt stays first (truncate keeps it), so prompt caching holds.
        The state block is appended to a copy and never persisted to history.
        """
        ctx = chat_ctx.copy()
        before = list(ctx.items)
        ctx.truncate(max_items=self._max_items)
        kept = {item.id for item in ctx.items}
        trimmed = [
            (_SPEAKER_LABEL[item.role], item.text_content or "")
            for item in before
            if item.id not in kept
            and isinstance(item, llm.ChatMessage)
            and item.role in _SPEAKER_LABEL
        ]
        self._ctl.state.trimmed_messages = len(trimmed)
        self._ctl.state.earlier_summary = summarize_trimmed(trimmed)
        self._ctl.log_event("llm_input", **_context_tail(ctx))
        ctx.add_message(role="system", content=self._ctl.state_block())
        return ctx

    async def llm_node(
        self,
        chat_ctx: llm.ChatContext,
        tools: list[llm.Tool],
        model_settings: ModelSettings,
    ) -> AsyncIterator[Any]:
        """Stream the persona reply one checked sentence at a time.

        A sentence that trips the output filter is never spoken. If nothing was spoken yet,
        the reply is regenerated once with a corrective instruction; otherwise the rest of
        the reply is dropped.
        """
        ctx = self._prepare_context(chat_ctx)
        spoke = False
        said: list[str] = []
        call_ids: list[str] = []
        try:
            for attempt in range(2):
                hit: FilterHit | None = None
                released = passthrough_sent = False
                buffer = ""
                stream = Agent.default.llm_node(self, ctx, tools, model_settings)
                async with aclosing(stream) as chunks:  # type: ignore[type-var]
                    async for chunk in chunks:
                        text, passthrough = _split_chunk(chunk)
                        if passthrough is not None:
                            passthrough_sent = True
                            for call in _tool_calls(passthrough):
                                call_ids.append(call.call_id)
                                self._spoke_by_call[call.call_id] = spoke
                            yield passthrough
                        if not text:
                            continue
                        sentences, buffer = split_complete_sentences(buffer + text)
                        for sentence in sentences:
                            hit = self._filter.check(sentence)
                            if hit:
                                break
                            released = spoke = True
                            said.append(sentence)
                            yield sentence
                        if hit:
                            break
                if hit is None and buffer.strip():
                    hit = self._filter.check(buffer)
                    if hit is None:
                        spoke = True
                        said.append(buffer)
                        yield buffer
                if hit is None:
                    return
                regenerate = attempt == 0 and not released and not passthrough_sent
                self._ctl.record_filter_hit(hit, "regenerated" if regenerate else "dropped")
                if not regenerate:
                    return
                ctx = ctx.copy()
                ctx.add_message(role="system", content=CORRECTIVE_INSTRUCTION)
        finally:
            # Text can stream after a tool call chunk, so record the final answer.
            for call_id in call_ids:
                self._spoke_by_call[call_id] = spoke
                self._spoken_text_by_call[call_id] = "".join(said)

    def spoke_before(self, context: RunContext) -> bool:
        """Did the generation that called this tool speak? Unknown counts as no."""
        return self._spoke_by_call.pop(context.function_call.call_id, False)

    # Tools (schemas shared with the dry run via persona.TOOL_SPECS)

    @function_tool(raw_schema=TOOL_SPECS["end_call"])
    async def end_call(self, raw_arguments: dict[str, object], context: RunContext) -> None:
        reason = str(raw_arguments.get("reason", ""))[:200]
        self._ctl.log_event("tool_end_call", reason=reason)
        await context.wait_for_playout()  # the generation is finished, so its flag is final
        said = self._spoken_text_by_call.pop(context.function_call.call_id, "")
        blocked = hangup_blocker(said)
        if blocked:
            # Hanging up after a question, or mid-sentence with no goodbye, sounds broken to the
            # other side. Keep the call going; the persona ends it on a later turn, or the hard
            # timer does.
            self._spoke_by_call.pop(context.function_call.call_id, None)
            self._ctl.log_event("end_call_deferred", reason=blocked)
            raise StopResponse()
        if not self.spoke_before(context):
            # Goodbye first, always.
            context.session.say(random.choice(GOODBYES), allow_interruptions=False)
        self._ctl.hangup_when_quiet("completed", reason or "persona ended the call")
        raise StopResponse()

    @function_tool(raw_schema=TOOL_SPECS["send_dtmf"])
    async def send_dtmf(self, raw_arguments: dict[str, object], context: RunContext) -> str:
        digits = str(raw_arguments.get("digits", "")).strip()
        if not digits or len(digits) > DTMF_MAX_KEYS or any(c not in DTMF_ALLOWED for c in digits):
            return f"Invalid keys. Use up to {DTMF_MAX_KEYS} of 0-9, * and #."
        participant = self._ctl.ctx.room.local_participant
        for digit in digits:
            await participant.publish_dtmf(code=_dtmf_code(digit), digit=digit)
            await asyncio.sleep(0.25)
        self._ctl.log_event("tool_send_dtmf", digits=digits)
        raise StopResponse()


# Worker


def prewarm(proc: JobProcess) -> None:
    proc.userdata["vad"] = silero.VAD.load()


# Calls run strictly one at a time, so one warm job process is enough.
server = AgentServer(setup_fnc=prewarm, num_idle_processes=1)


def _names_to_mask(scenario: Scenario) -> list[str]:
    names = [scenario.persona.name]
    names += [v for k, v in scenario.hidden_facts.items() if k.endswith("_name")]
    return names


def _dial_options(settings: Settings, max_duration_s: float) -> DialOptions:
    d = settings.dialing
    return DialOptions(
        trunk_id=settings.secrets.sip_outbound_trunk_id,
        caller_id=settings.secrets.caller_id_number,
        participant_identity=SIP_IDENTITY,
        krisp_enabled=d.krisp_enabled,
        ringing_timeout_s=d.ringing_timeout_s,
        max_call_duration_s=int(max_duration_s) + 15,
        retries=d.setup_retries,
        backoff_base_s=d.backoff_base_s,
    )


@server.rtc_session(agent_name=AGENT_NAME)
async def entrypoint(ctx: JobContext) -> None:
    settings = get_settings()
    try:
        meta = DispatchMetadata.model_validate_json(ctx.job.metadata or "")
    except ValueError as exc:
        raise DialMetadataError(f"bad dispatch metadata: {exc}") from exc
    scenario = load_scenario(settings.paths.scenarios / f"{meta.scenario_id}.yaml")
    setup_logging(extra_names=_names_to_mask(scenario))

    call_dir = settings.paths.calls / artifact_base(meta.call_number, scenario.id)
    call_dir.mkdir(parents=True, exist_ok=True)
    ledger = Ledger(settings.paths.ledger, settings.paths.audit, settings.costs)
    ctl = CallController(
        ctx=ctx, settings=settings, scenario=scenario, meta=meta, ledger=ledger, call_dir=call_dir
    )

    # Guardrails, worker side. The CLI checks these too, but the worker is the last line.
    lock = DialLock(
        settings.paths.dial_lock,
        owner=ctx.job.room.name,
        stale_after_s=settings.caps.max_call_seconds + 300,
    )
    try:
        check_kill_switch(settings.paths.stop_file)
        check_caps(ledger, meta.run_id, settings.caps, settings.costs)
        lock.acquire()
    except GuardrailError as exc:
        log.error("guardrail refused call: %s", exc)
        ctl.refuse(str(exc))
        ctx.shutdown(reason="guardrail refusal")
        return
    ctl.lock = lock
    ctl.open_debug_log()
    ctx.add_shutdown_callback(ctl.finalize)
    ledger.begin_call(
        call_number=meta.call_number,
        run_id=meta.run_id,
        scenario_id=scenario.id,
        room=ctx.job.room.name,
        destination=ALLOWED_DESTINATION,
    )
    ctl.in_ledger = True

    await ctx.connect()
    session = build_session(settings, scenario, ctx.proc.userdata["vad"])
    agent = PatientAgent(
        ctl=ctl,
        instructions=build_system_prompt(scenario, settings.secrets.caller_id_number),
        output_filter=OutputFilter(),
        history_turns=settings.timing.history_turns,
    )
    ctl.attach_session(session)
    ctx.room.on("participant_disconnected", ctl.on_participant_disconnected)
    ctx.room.on("track_subscribed", ctl.on_track_subscribed)

    # Start the pipeline before dialing so audio flows the moment the clinic picks up.
    session_started = asyncio.create_task(
        session.start(
            agent=agent,
            room=ctx.room,
            room_options=room_io.RoomOptions(participant_identity=SIP_IDENTITY),
        )
    )
    # Any failure from dialing through linking the clinic participant must still delete the
    # room, so a half-set-up call never keeps the line open or the worker busy.
    try:
        result = await dial_clinic(
            ctx.api,
            room_name=ctx.job.room.name,
            opts=_dial_options(settings, ctl.state.max_duration_s),
        )
        ctl.dial_attempts = result.attempts
        ctl.on_answered()
        await session_started
        ctl.install_recorder(session)
        participant = await ctx.wait_for_participant(identity=SIP_IDENTITY)
        ctl.on_clinic_participant(participant)
    except DialFailed as exc:
        log.error("%s", exc)
        session_started.cancel()
        await ctl.fail_setup(exc)
    except Exception as exc:
        log.exception("call setup failed")
        session_started.cancel()
        await ctl.abort_setup(exc)
