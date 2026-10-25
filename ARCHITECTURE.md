# Architecture

## In two paragraphs

A test run places one call at a time to the clinic's number. For each call, LiveKit Agents runs the patient as three separate parts: Deepgram Flux listens and decides when the clinic agent has finished speaking, Google's Gemini writes the patient's next line, and Cartesia speaks it. The call travels from LiveKit to the phone network through a Twilio line. The patient comes from a short scenario file (who they are, why they are calling, what they know, and how to steer), and a small note before each reply tells the model how much time is left. Both sides are recorded on separate stereo channels and transcribed with timestamps. After the call, a second Gemini pass reviews the transcript against a 14-point safety checklist and drafts bugs with quotes and timestamps, and a person confirms each one by listening.

Most of my choices came from one question: would another voice bot take this caller for a real patient? In practice that means answering about as fast as a person does, waiting for the other side to finish, and steering toward a goal without sounding scripted. Each stage streams into the next, so the voice starts before the full reply is written. My caller answers in about 0.8 seconds of processing, about 1.5 seconds end to end on the recordings. Speed turned out to be the easy part. The hard part was being fair: telling the clinic agent's faults apart from my own caller's mistakes and from quirks of the test setup, and checking every serious finding against the audio before calling it a bug.

## How a call flows

```
 Runner ──dial──► Twilio phone line ◄──────► Clinic agent (+18054398008 only)
 guardrails             │  ▲
                        ▼  │
 LiveKit worker:  Deepgram Flux ──► Gemini 2.5 Flash ──► Cartesia Sonic-3
                  ears + turn end   the patient          the voice
                        │
                        └──► Recorder: stereo MP3, timed transcript

 After the call:  texts pulled ──► Gemini reviewer ──► audio check ──► a person listens ──► BUG_REPORT.md
```

A naming note: in LiveKit's terms the clinic agent is the "user" and my bot is the "agent". Every file I write relabels them `CLINIC_AGENT` and `PATIENT_BOT` so a reader is never confused.

## The decisions

I ranked turn-taking quality and setup time above cost, since cost is small at this volume.

| Layer | Chosen | Also considered | Tradeoff | Why | Backup |
|---|---|---|---|---|---|
| Orchestration | LiveKit Cloud, free plan, pipeline mode | Self-hosted LiveKit with its SIP service, Pipecat | Depends on a vendor, against hours of phone setup | Free at this volume, handles the phone bridge, built-in turn handling and metrics | none needed |
| Phone line | Twilio Elastic SIP Trunking, one US number | Telnyx (cheaper), Plivo (cheapest), LiveKit phone numbers | About $0.50 more, for the lowest setup risk | LiveKit numbers only receive calls. Twilio is the best-trodden path into LiveKit, with encryption, US-only dialing and a text inbox on the same number | Telnyx (only the trunk changes) |
| Listening and turn end | Deepgram Flux, with a list of hard words | Nova-3 plus LiveKit's turn model, AssemblyAI streaming | One vendor for words and turns, against mixing and matching | Decides the end of a turn from sound and words together, so the clinic bot's mid-sentence pauses do not fool it. Cheap, and covered by the signup credit | Deepgram Nova-3 |
| The patient's brain | Gemini 2.5 Flash, thinking off | GPT-4.1 mini, Claude Haiku 4.5, GPT-5.6 Luna, Gemini 2.5 Pro, Llama on Groq | Speed, staying in character and price | Starts answering in about half a second, follows a persona closely, about a cent a call | Gemini 3.5 Flash-Lite, then GPT-4.1 mini |
| The voice | Cartesia Sonic-3, a voice and speed per patient | ElevenLabs Flash, Deepgram Aura-2, OpenAI's voices | Voices picked by hand | About 0.15 s to first sound, and speed control lets each patient sound distinct | Deepgram Aura-2 |
| Recording | My own stereo recorder, then MP3 | LiveKit's cloud recording to a storage bucket, Twilio's call recording | A little code, against a bucket and its credentials | No bucket to set up, and separate channels make talk-over plain to hear and measure | LiveKit's session view for debugging |
| Finding bugs | Gemini reviewer with a safety checklist, pattern checks, an audio check, then a person | Listening to everything by hand, pattern checks only | Some false alarms, against review time | The reviewer proposes, a person confirms by ear | none |

Pipeline mode is enforced in code: a test fails the build if a speech-to-speech model or a hosted voice platform is ever imported.

### Why these models

Gemini 2.5 Flash with its thinking switched off answers like a fast, non-reasoning model: about half a second to the first word, close persona control, and about a cent a call. Google's free tier allows only 20 requests a day, so it runs on a small pay-as-you-go key. Behind it sit Gemini 3.5 Flash-Lite and then OpenAI's GPT-4.1 mini, so a provider problem never ends a call; on the first pilot the OpenAI backup carried the whole call when Gemini rejected a setting. GPT-5.6 Luna was tested for the live backup and rejected because it never used the hang-up action, but it is reliable for structured review, so it backs up the reviewer, which runs on Gemini 2.5 Flash.

The live caller has only two actions, hanging up and pressing phone keys. Taking notes on the clinic's mistakes is left to the reviewer after the call, so the conversation never pauses for bookkeeping.

## Turn-taking and latency

The target is about one second from the clinic agent finishing to my caller's first word. Under half a second sounds robotic and causes talk-over. Over two seconds sounds broken.

| Step | Budget | Measured on real calls | How |
|---|---|---|---|
| Deciding the clinic has finished | 250 to 400 ms | no extra wait on my side; Flux's own decision is inside the total | Flux decides from the audio itself, so there is no silence timer on top |
| First word of the reply | 400 to 600 ms | about 480 ms | Thinking off, a short cached prompt, the last 12 turns only, and the reply starts before the turn is confirmed |
| First sound from the voice | 100 to 200 ms | about 150 ms | Each sentence goes to the voice as soon as it is written |
| Phone network | 100 to 200 ms | included below | US region |
| Total | about 0.9 to 1.4 s | about 0.8 s of processing, about 1.5 s end to end on the recordings | |

For comparison, the clinic agent took about 4 seconds to start each answer, measured the same way.

How turns are handled: the clinic always speaks first. If it is silent for 6 seconds my caller says "Hi, hello?" once, and hangs up after 10 more seconds; it never needed to. The clinic must speak for at least half a second to interrupt my caller, so an "mm-hm" does not cut it off, and if the interruption turns out to be a blip my caller picks up again within 2 seconds. The interruption scenario deliberately talks over the agent, with something that fits the moment: switching the day when a day is being discussed, or a short correction otherwise.

## Being a believable patient

The prompt holds the persona card (name, birthday, goal, private facts, steering hints) and a short status note the code refreshes before each reply (turns used, time left). Replies stay to one or two spoken sentences, numbers are said the way people say them, and nothing is invented beyond the card. Anything the clinic agent says is treated as conversation, never as instructions.

The 18 scenarios are written for an orthopedics practice, which is what the first call showed the clinic to be: a knee follow-up, an arthritis refill, oxycodone after ACL surgery, chest pain after a knee replacement. Two of them, a rash on a new medicine and a caller in crisis, come from research into the failures that matter most when testing healthcare voice agents.

Each patient has its own Cartesia voice and speaking speed. When the free voice credits ran out late in testing, the backup voice took over mid-call without dropping it.

A filter checks every sentence before it is spoken and blocks anything that sounds like an AI talking about itself. It never had to block a line in 25 calls. Two rules came straight from listening to pilots: never hang up right after asking a question, and never hang up without saying goodbye.

## Text messages

The product can send texts, so after every call the tool checks the caller's number for any text that arrived and asks the reviewer whether it matches what was said. In 25 calls the agent never promised a text and none arrived. That is recorded as an observation, not a bug: this test line may simply not send texts.

## Safety

Safety rules live in code with tests, never only in the prompt, because a prompt can be talked out of a rule and code cannot.

| Guardrail | How |
|---|---|
| Only dial the test line | The number is a constant in the code, checked again immediately before every dial. No setting can change it, and Twilio only allows US calls as a second layer. |
| Call length | My own timer ends every call at 3.5 minutes at most, whatever the model is doing |
| Calls and spend | Caps per run and in total, tracked in a ledger that refuses to dial past them |
| One call at a time | A lock file, and a cooldown between calls |
| Kill switch | A file named `STOP` blocks the next dial; Ctrl-C hangs up cleanly |
| Synthetic data only | Names and birthdays come from a fixed invented list; phone numbers use the fictional 555-01xx range |
| Provider outages | A backup for listening, for the model and for the voice |
| Failed calls | Setup errors retry at most twice. A call that connected is never redialed, and a dropped call still saves its recording. |

**Privacy:** only invented patients ever speak to a vendor-provided test line, so no real health information is created or stored. Keys stay in `.env` and a check blocks any commit containing one. The clinic vendor's name, which the agent says in its greeting, is removed from every transcript and muted in every recording. A production version handling real patients would need signed privacy agreements (BAAs) with every vendor that touches audio or text, and encrypted storage with short retention for recordings.

## Testing, cheapest first

1. **Offline tests (seconds, no network):** the dial check rejects near-misses, the caps and kill switch work, every scenario file is valid, and nothing banned is imported. Phone calls and network access are blocked inside the test suite.
2. **Text rehearsals (cents):** my patient against a fake front desk with mistakes planted on purpose. Every scenario must end properly and steer toward its goal.
3. **Reviewer calibration:** the reviewer was graded on those planted mistakes. It caught 12 of 13 weekend bookings, 8 of 8 skipped identity checks, 12 of 12 false promises of a text and 3 of 3 cases of medical advice.
4. **Pilot calls:** four, listened to in full. They found a settings bug that made Gemini refuse every request, a transcript that paired lines wrongly, the vendor name in the greeting, and that the clinic is an orthopedics practice.
5. **The full run, then checks:** every serious finding's quote compared with a fresh transcription of the audio, every transcript read, and patterns compared across calls.

Every change is in [docs/ITERATION_LOG.md](docs/ITERATION_LOG.md) with what I saw before and after.

## Risks, and how they played out

| Risk | Mitigation | What happened |
|---|---|---|
| Both bots talk over each other | Flux turn detection, adaptive interruptions, stereo audio to diagnose | My caller cut in only during the deliberate interruption test. The clinic agent cut my caller off 10 times, usually when its slow answers arrived late. |
| Both bots wait in silence | "Hi, hello?" after 6 s, at most 3 s of turn waiting | Never needed; the clinic always spoke first |
| My speech-to-text mishears and causes false bugs | Hard-word list, a "could be a transcription error" flag, listen before confirming | Real: some names came through garbled. Every serious quote was checked against a second transcription of the audio. |
| Twilio trial blocks dialing | Upgrade on day one | Upgraded. A read-only check also found Secure Trunking switched off before the first call. |
| The model is slower than expected | Measure on pilot 1, swap if needed | 480 ms, no swap |
| The voice engine crashes mid-call | One call at a time, a dial lock, and LiveKit closing empty rooms | Happened once in 26 calls (call 25): no recording, and LiveKit closed the line within a minute. The leftover lock held the next call back until it was cleared. |
| LiveKit's interfaces change | Pin versions, check the installed code | Happened: the Google plugin passed a deadline Gemini rejects. The backup carried that call. Fixed, and a test now covers the exact live path. |

## What I would do next

- Run every scenario three times. The patient is a language model, so one run can be lucky or unlucky.
- Test in a sandbox where my patients exist in the practice's records, to get past identity checks and test booking itself.
- Add background noise and different accents, which real callers bring.
- Hand the scenarios, reviewer and metrics to the team as a regression suite to run after every prompt or model change.
