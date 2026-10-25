# Call 04: refill_routine

- Scenario: refill_routine, Routine refill to a named pharmacy
- Goal: Request a refill of meloxicam 15 milligrams, once daily, sent to Mesa Verde Pharmacy on State Street, and learn when it will be ready.
- Date: 2026-10-23 07:42 UTC
- Duration: 02:18
- Outcome: clinic_hangup, the clinic agent hung up after a real exchange (clinic side disconnected, goal in_progress)
- Bot goal status at end: in_progress
- Audio: ../recordings/04_refill_routine.mp3 (left: clinic agent, right: patient bot)

## Metrics

- Reply latency p50 / p95: 0.79 s / 1.23 s (9 replies)
- LLM TTFT p50: 0.48 s, TTS first byte p50: 0.15 s, end-of-turn delay p50: 0.00 s
- Turns: 28 (clinic 19, bot 9); ended by: clinic
- Overlaps: 3 (1.5 s total); interruptions by clinic agent: 2, by bot: 0
- Dead air over 3 s: 4 (3.2 s at 19 s, 5.9 s at 47 s, 3.9 s at 63 s, 3.6 s at 81 s)

## Transcript

[00:00] CLINIC_AGENT: This call may be recorded for quality and training purposes.  
[00:06] CLINIC_AGENT: Thanks for calling Pivot Point Orthopedics, part of [redacted]. How may I help you today?  
[00:13] PATIENT_BOT: Yes, hello. I need a refill of my arthritis pill for my knee.  
[00:22] CLINIC_AGENT: I see you're calling from the number we have on file.  
[00:24] CLINIC_AGENT: Am I speaking with Gloria  
[00:27] PATIENT_BOT: No, this is Walter Henshaw. That's H E N S H A W.  
[00:40] CLINIC_AGENT: Please provide your full date of birth as well.  
[00:43] PATIENT_BOT: September thirtieth, nineteen forty-eight.  
[00:53] CLINIC_AGENT: Just to confirm,  
[00:54] CLINIC_AGENT: I have your name as Walter Henshaw.  
[00:56] CLINIC_AGENT: your date of birth as September thirtieth nineteen forty eight.  
[00:59] CLINIC_AGENT: Is that correct?  
[01:01] PATIENT_BOT: Yes, that's right.  
[01:06] CLINIC_AGENT: Would you like to use your phone number to help look up your record?  
[01:10] CLINIC_AGENT: If so, please tell me the number you have on file with us.  
[01:15] CLINIC_AGENT: If you're not sure, just let me know.  
[01:16] PATIENT_BOT: My phone number is eight zero five, nine nine eight, seven nine one zero.  
[01:24] CLINIC_AGENT: I have your phone number as eight zero five nine nine eight seven nine one zero  
[01:30] PATIENT_BOT: That's correct. [cut off]  
[01:30] CLINIC_AGENT: And your date of birth as September thirtieth nineteen forty eight.  
[01:34] CLINIC_AGENT: Is that correct?  
[01:36] PATIENT_BOT: Yes, that's right. So I'm calling about a refill for my meloxicam. It's for my knee.  
[01:45] CLINIC_AGENT: I can't proceed further right now, but I can make sure our clinic support team follows up with you.  
[01:51] CLINIC_AGENT: I'll connect you to our patient support team. Please stay on the line.  
[01:54] CLINIC_AGENT: transferring you now. Thank you.  
[01:56] PATIENT_BOT: Oh, okay. Thank you. [cut off]  
[01:57] CLINIC_AGENT: Hello. You've reached the [redacted] test line. Goodbye.  
[02:02] PATIENT_BOT: Hello? I was just transferred. I need a refill for my meloxicam.  
