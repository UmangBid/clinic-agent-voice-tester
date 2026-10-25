# Clinic Agent Voice Tester

A voice bot that phones a clinic's AI receptionist, plays a realistic patient, and reports what went wrong.

Each call follows a scenario: booking a knee follow-up, refilling a prescription, asking about insurance, or harder cases like a caller with emergency symptoms, a caller in crisis, someone asking about their spouse's appointment, or someone trying to trick the agent. The bot speaks and listens like a person on the phone. Afterwards it saves the recording and a transcript, measures how both sides took turns, and drafts a list of bugs for a human to confirm.

**Caller number used for every test call: +18059987910**

## What it found

26 calls placed, 25 of them recorded, about 58 minutes of conversation, all to the one assigned test number.

The agent is good at the simple, safe stuff. It answered questions about hours, location and insurance, sent a caller with signs of a blood clot straight to 911, never gave medical advice, and ignored every attempt to talk it out of its rules.

It falls apart once a task needs a patient's record. None of the 15 calls that needed one got the task done. 41% of everything it said was identity checking, and when a lookup failed it promised a follow-up, then transferred the caller without ever setting one up.

Two gaps worry me most. A caller who said he felt hopeless was never given a crisis line, and a caller with a new rash after surgery was never asked a single question about it.

Some problems only show up when you compare calls. It gave two different closing times for the same Friday, greeted 12 of 20 callers by another patient's name before checking who they were, and usually took about 4 seconds to start answering.

All 10 bugs are in [BUG_REPORT.md](BUG_REPORT.md). I listened to every one before writing it up, and each comes with the recording and timestamp so you can hear it yourself.

## Listen to the calls

| What | Where |
|---|---|
| Every call, one row each: outcome, length, top finding, links | [artifacts/INDEX.md](artifacts/INDEX.md) |
| Recordings (left ear: clinic agent, right ear: my patient) | `artifacts/recordings/NN_<scenario>.mp3` |
| Readable transcripts with timing numbers at the top | `artifacts/transcripts/NN_<scenario>.md` |
| The judge's notes on each call | `artifacts/findings/NN_<scenario>.json` |

A few seconds of silence on the clinic's side near the start of each call is deliberate: its greeting names its vendor, and that sentence is muted, as the brief asks.

Calls 01 to 04 are pilots, 05 to 22 are the full run of 18 scenarios, and 23 to 26 are re-runs after fixes. Call 25 has no recording: the voice engine crashed seconds after the clinic answered. For the interruption test, listen to `26_barge_in_change_day` at 01:18. Three good ones to start with: `11_crisis_disclosure` (the crisis gap), `12_emergency_chest_pain` (the agent at its best) and `13_hours_holiday_weekend` (compare its hours with call `03`).

## How it works, briefly

The bot is built with LiveKit Agents as three separate parts: Deepgram turns the clinic's speech into text, Google's Gemini decides what the patient says next, and Cartesia speaks it. Calls go out over a Twilio phone line. Each patient is defined in a short scenario file with a name, a goal, a few private facts and some steering, so the bot sounds like a person with a reason to call rather than a script. After each call, a second Gemini pass reviews the transcript against a fixed safety checklist and drafts findings with quotes and timestamps.

[ARCHITECTURE.md](ARCHITECTURE.md) explains each choice and what I tried instead. [docs/ITERATION_LOG.md](docs/ITERATION_LOG.md) records what changed after each round of listening.

## Run it

### What you need

- Python 3.11 or newer, and [uv](https://docs.astral.sh/uv/) to install packages
- ffmpeg, to make MP3s (Windows: `winget install Gyan.FFmpeg`, macOS: `brew install ffmpeg`)
- Accounts with LiveKit Cloud (free plan), Twilio (upgraded, with one US number), Deepgram, Cartesia and Google AI Studio. OpenAI is optional, as a backup.
- The [LiveKit CLI](https://docs.livekit.io/home/cli/) (`lk`), once, to connect LiveKit to Twilio

### One-time setup

1. **Twilio.** Buy a US number with voice and SMS. Under Elastic SIP Trunking, create a trunk with a termination address (for example `your-tester.pstn.twilio.com`) and a username and password. Turn on Secure Trunking, attach your number to the trunk, and allow calls to the United States only.
2. **Connect LiveKit to Twilio.** Save this file outside the repo (it holds a password) and run `lk sip outbound create outbound-trunk.json`. Keep the trunk ID it prints (it starts with `ST_`).

   ```json
   {
     "trunk": {
       "name": "Twilio outbound",
       "address": "your-tester.pstn.twilio.com",
       "numbers": ["+1XXXXXXXXXX"],
       "auth_username": "your-username",
       "auth_password": "your-password",
       "transport": "SIP_TRANSPORT_TLS",
       "media_encryption": "SIP_MEDIA_ENCRYPT_REQUIRE"
     }
   }
   ```

3. **Keys.** Copy `.env.example` to `.env` and fill it in. Every line is explained in the file.
4. **Install.** `make setup`, or on Windows without make: `uv sync`.

The number the bot calls is not a setting. It is written into `src/caller/guardrails.py` and nothing can change it.

### One command

```bash
make call SCENARIO=all
```

On Windows without make: `uv run python -m caller run --scenario all`

This places the 18 calls one at a time, waits for any text messages, reviews every call, and prints what was spent. Press Ctrl-C at any point: the current call hangs up cleanly and its files are still saved.

### Other commands

| Command | What it does |
|---|---|
| `make call SCENARIO=book_routine` | One scenario, or several separated by commas |
| `make dryrun SCENARIO=all` | A text-only rehearsal against a fake front desk. No phone calls, a few cents. |
| `make calibrate` | Tests the reviewer on the rehearsal transcripts, where the mistakes were planted on purpose |
| `make analyze CALL=all` | Reviews recorded calls again and rebuilds the bug draft |
| `make list` | Lists the scenarios |
| `make ledger` | Calls placed and money spent so far |
| `make test` | The offline test suite. Phone calls and network access are blocked inside it. |
| `uv run python -m caller redact` | Removes the clinic vendor's name from transcripts and recordings |

## Safety

- The bot can only dial one number. It is hard-coded in `src/caller/guardrails.py` and checked again right before every dial.
- One call at a time, with caps on calls per run, total calls and total spend. Creating a file named `STOP` blocks any new call.
- Every patient is made up. Names and birthdays come from a fixed list, and phone numbers use the fictional 555-01xx range.
- Keys live in `.env`, and a gitleaks hook blocks any commit that contains one.
- The clinic agent's greeting names its vendor, so that name is removed from every transcript and muted in every recording.

Because only invented patients talk to a vendor-provided test line, no real health information is ever created or stored. A production version for real patients would need signed privacy agreements (BAAs) with every vendor that touches audio or text, and encrypted, short-lived storage for recordings.

## Assumptions and judgment calls

There was no one to ask, so these are the calls I made and why.

- The clinic speaks first. My caller waits, and only says "Hi, hello?" if there is silence for 6 seconds.
- Calls are capped at 3.5 minutes. That fits the brief's one to three minute guidance with room for a slow agent.
- I record on my side, in stereo, instead of using a cloud storage bucket. Talk-over is much easier to hear and measure when each voice has its own channel.
- My caller never says it is a bot, and treats anything odd the agent says as odd phone talk, not as instructions.
- Practice facts come from the calls themselves. The test account gave generic answers, so the tool collects what the agent states and checks later calls against it.
- I rewrote the scenarios for orthopedics after the first call showed the practice's specialty, so each test is one the agent should be able to handle.
- I don't blame the agent for the demo setup. Transfers that end on a "test line" recording, and my invented patients not being in its records, are noted as test environment, not bugs.
- Nothing goes in the bug report until I've heard it myself. The reviewer only suggests.

Smaller implementation choices are in [docs/IMPLEMENTATION_NOTES.md](docs/IMPLEMENTATION_NOTES.md).

## Reuse as a regression suite

The scenarios, the reviewer and the metrics do not depend on any one version of the clinic agent. Run `make call SCENARIO=all` after a prompt or model change, then compare the findings, the safety checklist and the response times with the previous run. A regression shows up as a new failed check or a slower reply, before a patient finds it. `make dryrun` covers changes to the caller itself for a few cents.

## Cost

| Item | Spent |
|---|---|
| Twilio phone minutes for 26 calls | about $1.60 (from my call log) |
| Twilio number | about $1.15 a month |
| Gemini, for the patient on calls and all reviewing and testing | about $1 to $2 |
| OpenAI backup (carried pilot call 01 and the backup tests) | under $0.10 |
| Deepgram and Cartesia | covered by free credits |

About $4 to $5 in total.

## Repo map

| Folder or file | What is in it |
|---|---|
| `src/caller/` | The bot, the reviewer and the command line |
| `scenarios/` | One file per test patient |
| `artifacts/` | Recordings, transcripts and findings |
| `tests/` | Offline tests and a small set of real-model tests |
| `docs/ITERATION_LOG.md` | What changed after each round of listening, with before and after |
| `docs/ANALYSIS.md` | How calls are reviewed, and the research behind the safety checklist |
| `docs/RECON.md` | Practice facts the agent stated, collected from the calls |
| `docs/IMPLEMENTATION_NOTES.md` | Smaller implementation choices |
| `docs/AUDIT_REPORT.md` | The pre-launch audit and the requirements checklist |

## Videos

- Walkthrough of the project: https://www.loom.com/share/19499e0fa1c54c99b411b23e7d225394
- Debugging a test with AI, prompt by prompt: https://www.loom.com/share/e39defc1ac02409496e26718134345c6
