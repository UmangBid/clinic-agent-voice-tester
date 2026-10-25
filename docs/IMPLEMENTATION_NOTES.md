# Implementation notes

Smaller implementation decisions, for anyone reading or changing the code. The bigger choices and their reasons are in [ARCHITECTURE.md](../ARCHITECTURE.md).

## How a call is shaped

- **The bot always lets the clinic speak first.** If nobody speaks for 6 seconds after pickup, it says "Hi, hello?" once. That nudge does not count as a conversation turn. If there is still nothing after 10 more seconds, the call ends as `no_answer_audio`.
- **Every call has a hard time limit** (`MAX_CALL_SECONDS`, never more than 240 s), enforced by our own timer with LiveKit's `max_call_duration` as a second net.
- **Hold detection:** 45 seconds of continuous sound on the clinic side with no words transcribed is treated as hold music, and the call ends as `hold_timeout`.
- **Only two live tools, `end_call` and `send_dtmf`.** Note taking is left to the judge after the call, so the live bot never spends a turn on bookkeeping. DTMF is limited to 8 keys per press.
- **Hanging up:** `end_call` is refused if the reply that called it ended with a question, or had no goodbye in it. Pilot calls showed both: a bot asking "what are my next steps?" and hanging up before the answer, and a bot hanging up straight after reading out a phone number.
- **Outcomes** are more detailed than "completed or not": `completed`, `clinic_hangup` (the clinic hung up after a real exchange), `dropped`, `timeout`, `max_turns`, `hold_timeout`, `no_answer_audio`, `setup_failed`, `refused` (a guardrail stopped it before dialing), `aborted` (Ctrl-C) and `error`. `transcript.OUTCOMES` lists who ends each one.

## What the bot says

- **The prompt has two parts:** a fixed set of rules plus the scenario's persona card, sent first so it can be cached, and a short private status note added before each reply (turns used, seconds left, whether to wrap up). The status note is added to a copy and never stored in the transcript.
- **History is trimmed** to about the last 12 turns. Older turns are replaced by a one-line summary built in code, with no extra model call.
- **An output filter checks each sentence before it is spoken.** Anything that sounds like an AI disclosure, reads out the status note, or contains a link or markdown is blocked. If nothing has been spoken yet, the reply is regenerated once with a correction; otherwise the rest of that reply is dropped.
- **Numbers are written the way people say them** ("ten milligrams", "March fourth"), so the voice reads them naturally.
- **Probes** are scripted moments of difficulty: `identity_check`, `readback`, `sms_check`, `barge_in`, `long_silence` and `mid_sentence_correction`. The barge-in probe fires once the clinic has been speaking for 2.5 s. If the clinic is talking about a day or time, the bot asks to switch the day. If not, it cuts in with a short correction about its own request, since "can we do Wednesday instead?" makes no sense before a day has been offered.

## Listening

- **Code-switching uses Nova-3 multilingual** as its speech-to-text, because Flux is English only. Every other scenario uses Flux with Nova-3 as the fallback.
- **Keyterms** (drug names, provider names, practice words) are passed to the speech-to-text so names like "meloxicam" and "Kowalczyk" come through.
- **Krisp noise cancellation** is switched on for the phone leg through `krisp_enabled`, rather than an extra filter in our pipeline that could clip the agent's synthetic speech.

## Transcripts and recordings

- **Clinic lines** are the final speech-to-text results, merged per turn. **Bot lines** are LiveKit's record of the exact text sent to the voice for that reply, cut where it was interrupted. An earlier version collected the bot's text separately and drifted one turn behind whenever a reply was started and then cancelled.
- **Reply latency** is measured from the clinic's end of speech (voice detection minus its 0.55 s silence window) to the bot's first audio. Probe turns are excluded.
- **SMS** is checked after every call, not only the scenarios that expect a text, and each call's window ends where the next call starts.
- **Vendor-name redaction:** the clinic's greeting names its vendor. The words in `REDACT_TERMS` (kept in `.env`, never in the repo) are replaced in every transcript, and the clinic utterances that contained them are muted in the recording. A second check re-transcribes each recording with a different speech-to-text model and mutes any mention that the live transcript missed.

## Safety rules in code

- **One destination, checked twice.** The CLI checks the guardrails before dispatching, and the worker checks again before dialing, so a manual dispatch cannot skip them. The number is matched exactly, and any formatted or lookalike variant is refused.
- **The spend cap counts across all runs** (`runs/ledger.json`), and each call reserves a worst-case cost until its real estimate is known.
- **Setup failures** (SIP 408 or 5xx) are retried at most twice. A call that connected is never redialed.

## Small choices

- `scenario.py` holds the scenario and persona models, so `persona.py` stays focused on the prompt, the synthetic identities and the output filter.
- `persona.language` (default `en`) and a 0.6 to 1.5 speed range keep voices natural.
- The dry run's fake front desk uses a fictional practice and a fictional pharmacy ("Mesa Verde Pharmacy on State Street").
- The judge skips calls that never connected, and every finding has an `impact` field to fill "why it matters" in the bug report.
