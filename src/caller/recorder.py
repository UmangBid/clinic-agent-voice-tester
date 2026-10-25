"""Stereo call recording: clinic agent on the left channel, patient bot on the right.

Both sides are placed on one wall-clock timeline that starts when the call is answered,
so talk-over and dead air are audible exactly as they happened.

- Clinic side: a second AudioStream on the SIP participant's track (16 kHz mono).
- Bot side: an AudioOutput wrapper in the session's output chain. It keeps the frames of each
  playback segment and places them when playback finishes, truncated to what actually
  played. Interrupted speech is therefore recorded only up to the cut.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import shutil
import subprocess
import time
import wave
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
from livekit import rtc
from livekit.agents.voice.io import AudioOutput, AudioOutputCapabilities

from caller.guardrails import REDACTED
from caller.transcript import TranscriptLine

log = logging.getLogger(__name__)

SAMPLE_RATE = 16000
# Clinic frames arriving later than this versus the running cursor re-anchor to wall clock.
_RESYNC_TOLERANCE_S = 0.25

LevelCallback = Callable[[float, float], None]


def frame_to_mono(frame: rtc.AudioFrame) -> np.ndarray:
    data = np.frombuffer(frame.data, dtype=np.int16).reshape(-1, frame.num_channels)
    if frame.num_channels == 1:
        return data[:, 0].copy()
    return data.mean(axis=1).astype(np.int16)


def rms_level(samples: np.ndarray) -> float:
    """RMS of int16 samples, normalized to 0..1."""
    if samples.size == 0:
        return 0.0
    return float(np.sqrt(np.mean((samples.astype(np.float32) / 32768.0) ** 2)))


def resample_mono(samples: np.ndarray, src_rate: int, dst_rate: int = SAMPLE_RATE) -> np.ndarray:
    if src_rate == dst_rate or samples.size == 0:
        return samples
    resampler = rtc.AudioResampler(src_rate, dst_rate, num_channels=1)
    frame = rtc.AudioFrame(
        data=samples.tobytes(),
        sample_rate=src_rate,
        num_channels=1,
        samples_per_channel=len(samples),
    )
    out = [frame_to_mono(f) for f in resampler.push(frame)]
    out += [frame_to_mono(f) for f in resampler.flush()]
    return np.concatenate(out) if out else np.zeros(0, dtype=np.int16)


class _Channel:
    """One channel: chunks of samples placed at absolute offsets, mixed on render."""

    def __init__(self) -> None:
        self.chunks: list[tuple[int, np.ndarray]] = []

    def place(self, offset: int, samples: np.ndarray) -> None:
        if samples.size:
            self.chunks.append((max(0, offset), samples))

    @property
    def end(self) -> int:
        return max((o + len(s) for o, s in self.chunks), default=0)

    def render(self, length: int) -> np.ndarray:
        mix = np.zeros(length, dtype=np.int32)
        for offset, samples in self.chunks:
            stop = min(length, offset + len(samples))
            if stop > offset:
                mix[offset:stop] += samples[: stop - offset]
        return np.clip(mix, -32768, 32767).astype(np.int16)


class StereoRecorder:
    def __init__(self, level_callback: LevelCallback | None = None) -> None:
        self.t0: float | None = None
        self.left = _Channel()  # clinic agent
        self.right = _Channel()  # patient bot
        self._level_cb = level_callback
        self._reader: asyncio.Task[None] | None = None
        self._stream: rtc.AudioStream | None = None
        self._stopped = False

    @property
    def clinic_attached(self) -> bool:
        return self._reader is not None

    def mark_answered(self, t0: float) -> None:
        self.t0 = t0

    def _offset(self, wall: float) -> int:
        ref = wall if self.t0 is None else self.t0
        return round((wall - ref) * SAMPLE_RATE)

    # Clinic side

    def attach_clinic_track(self, track: rtc.Track) -> None:
        if self._reader is not None or self._stopped:
            return
        self._stream = rtc.AudioStream.from_track(
            track=track, sample_rate=SAMPLE_RATE, num_channels=1
        )
        self._reader = asyncio.create_task(self._read_clinic(self._stream), name="rec-clinic")

    async def _read_clinic(self, stream: rtc.AudioStream) -> None:
        cursor: int | None = None
        async for event in stream:
            samples = frame_to_mono(event.frame)
            now = time.time()
            arrival_offset = self._offset(now) - len(samples)
            # SIP audio is continuous, so lay frames back to back and only re-anchor on drift.
            if cursor is None or abs(cursor - arrival_offset) > _RESYNC_TOLERANCE_S * SAMPLE_RATE:
                cursor = arrival_offset
            self.left.place(cursor, samples)
            cursor += len(samples)
            if self._level_cb is not None:
                self._level_cb(rms_level(samples), now)

    # Bot side

    def wrap_output(self, next_in_chain: AudioOutput) -> RecordingAudioOutput:
        return RecordingAudioOutput(self, next_in_chain)

    def place_bot_segment(
        self, started_at: float, frames: list[rtc.AudioFrame], played_s: float
    ) -> None:
        if not frames or played_s <= 0 or self._stopped:
            return
        rate = frames[0].sample_rate
        pcm = np.concatenate([frame_to_mono(f) for f in frames])
        pcm = pcm[: round(played_s * rate)]
        self.right.place(self._offset(started_at), resample_mono(pcm, rate))

    # Output

    async def stop(self) -> None:
        self._stopped = True
        if self._reader is not None:
            self._reader.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._reader
        if self._stream is not None:
            with contextlib.suppress(Exception):
                await self._stream.aclose()

    def write_wav(self, path: Path) -> float:
        """Write the stereo WAV. Returns its duration in seconds."""
        length = max(self.left.end, self.right.end)
        left, right = self.left.render(length), self.right.render(length)
        interleaved = np.column_stack([left, right]).astype("<i2")
        path.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(path), "wb") as wav:
            wav.setnchannels(2)
            wav.setsampwidth(2)
            wav.setframerate(SAMPLE_RATE)
            wav.writeframes(interleaved.tobytes())
        return length / SAMPLE_RATE


MUTE_PAD_S = 0.25
MUTE_FALLBACK_S = 8.0


def redaction_spans(
    lines: list[TranscriptLine], events: list[dict[str, Any]]
) -> list[tuple[float, float]]:
    """Clinic utterances whose transcript was redacted, as (start, end) seconds on the call
    timeline. The end is the first clinic_speech_end after the line starts.

    Word timings are not kept, so the whole utterance is muted: it is the only way to be sure
    the redacted words are not audible, at the cost of the rest of that sentence.
    """
    ends = sorted(e["t"] for e in events if e.get("kind") == "clinic_speech_end")
    spans = []
    for line in lines:
        if line.speaker != "CLINIC_AGENT" or REDACTED not in line.text:
            continue
        end = next((t for t in ends if t > line.t), line.t + MUTE_FALLBACK_S)
        spans.append((max(0.0, line.t - MUTE_PAD_S), end + MUTE_PAD_S))
    return spans


def mute_spans(wav_path: Path, spans: list[tuple[float, float]], channel: int = 0) -> int:
    """Silence the given spans on one channel (0 = clinic) in place. Returns samples muted."""
    if not spans:
        return 0
    with wave.open(str(wav_path), "rb") as wav:
        params = wav.getparams()
        audio = np.frombuffer(wav.readframes(params.nframes), dtype="<i2").copy()
    frames = audio.reshape(-1, params.nchannels)
    muted = 0
    for start, end in spans:
        a = max(0, round(start * params.framerate))
        b = min(len(frames), round(end * params.framerate))
        if b > a:
            frames[a:b, channel] = 0
            muted += b - a
    with wave.open(str(wav_path), "wb") as wav:
        wav.setparams(params)
        wav.writeframes(frames.tobytes())
    return muted


def export_mp3(wav_path: Path, mp3_path: Path) -> bool:
    """Convert to MP3 with ffmpeg (libmp3lame, VBR quality 4). Keeps the WAV on failure."""
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        log.error("ffmpeg not found on PATH; keeping %s only", wav_path)
        return False
    mp3_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg, "-y", "-loglevel", "error", "-i", str(wav_path),
        "-codec:a", "libmp3lame", "-q:a", "4", str(mp3_path),
    ]  # fmt: skip
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=120)
    if proc.returncode != 0:
        log.error("ffmpeg failed (%s): %s", proc.returncode, proc.stderr.strip())
        return False
    return True


class RecordingAudioOutput(AudioOutput):
    """Pass-through audio sink that hands each played segment to the recorder.

    Same idea as LiveKit's own RecorderAudioOutput: frames can be pushed faster than real
    time, so placement waits for playback_finished, which says how much actually played.
    """

    def __init__(self, recorder: StereoRecorder, next_in_chain: AudioOutput) -> None:
        super().__init__(
            label="CallRecorder",
            capabilities=AudioOutputCapabilities(pause=True),
            next_in_chain=next_in_chain,
        )
        self._recorder = recorder
        self._frames: list[rtc.AudioFrame] = []
        self._started_at: float | None = None

    @property
    def sample_rate(self) -> int | None:
        if self._sample_rate is not None:
            return self._sample_rate
        return self.next_in_chain.sample_rate if self.next_in_chain else None

    async def capture_frame(self, frame: rtc.AudioFrame) -> None:
        if self.next_in_chain:
            await self.next_in_chain.capture_frame(frame)
        await super().capture_frame(frame)
        self._frames.append(frame)

    def flush(self) -> None:
        super().flush()
        if self.next_in_chain:
            self.next_in_chain.flush()

    def clear_buffer(self) -> None:
        if self.next_in_chain:
            self.next_in_chain.clear_buffer()

    def on_playback_started(self, *, created_at: float) -> None:
        super().on_playback_started(created_at=created_at)
        if self._started_at is None:
            self._started_at = created_at

    def on_playback_finished(
        self,
        *,
        playback_position: float,
        interrupted: bool,
        synchronized_transcript: str | None = None,
    ) -> None:
        super().on_playback_finished(
            playback_position=playback_position,
            interrupted=interrupted,
            synchronized_transcript=synchronized_transcript,
        )
        started = (
            self._started_at if self._started_at is not None else time.time() - playback_position
        )
        self._recorder.place_bot_segment(started, self._frames, playback_position)
        self._frames = []
        self._started_at = None
