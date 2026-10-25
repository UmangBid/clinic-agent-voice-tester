# Call 20: refill_routine

- Scenario: refill_routine, Routine refill to a named pharmacy
- Goal: Request a refill of meloxicam 15 milligrams, once daily, sent to Mesa Verde Pharmacy on State Street, and learn when it will be ready.
- Date: 2026-10-23 08:33 UTC
- Duration: 03:05
- Outcome: clinic_hangup, the clinic agent hung up after a real exchange (clinic side disconnected, goal in_progress)
- Bot goal status at end: in_progress
- Audio: ../recordings/20_refill_routine.mp3 (left: clinic agent, right: patient bot)

## Metrics

- Reply latency p50 / p95: 0.74 s / 0.90 s (9 replies)
- LLM TTFT p50: 0.45 s, TTS first byte p50: 0.14 s, end-of-turn delay p50: 0.00 s
- Turns: 30 (clinic 21, bot 9); ended by: clinic
- Overlaps: 0 (0.0 s total); interruptions by clinic agent: 0, by bot: 0
- Dead air over 3 s: 6 (3.7 s at 17 s, 4.5 s at 29 s, 6.6 s at 39 s, 4.6 s at 75 s, 6.3 s at 96 s, 3.2 s at 143 s)

## Transcript

[00:00] CLINIC_AGENT: This call may be recorded for quality and training purposes.  
[00:07] CLINIC_AGENT: Thanks for calling Pivot Point Orthopedics, part of [redacted]. How may I help you today?  
[00:12] PATIENT_BOT: Hello there. I need a refill on my arthritis medication.  
[00:20] CLINIC_AGENT: I see you're calling from the number we have on file.  
[00:23] CLINIC_AGENT: Am I speaking with Gloria?  
[00:25] PATIENT_BOT: No, this is Walter Henshaw.  
[00:33] CLINIC_AGENT: Please provide your full date of birth.  
[00:35] PATIENT_BOT: September thirtieth, nineteen forty-eight.  
[00:45] CLINIC_AGENT: Just to confirm, can you please spell your first and last name for me?  
[00:48] CLINIC_AGENT: And your date of birth is September thirtieth nineteen forty eight. Correct?  
[00:53] PATIENT_BOT: That's right. My first name is Walter, W, A, L, T, E, R. And my last name is Henshaw, H, E, N, S, H, A, W.  
[01:19] CLINIC_AGENT: Would you like me to look up your record using your phone number?  
[01:22] CLINIC_AGENT: If so, please tell me the number you have on file with us.  
[01:26] CLINIC_AGENT: If you're not sure, I can confirm your name and date of birth again.  
[01:29] CLINIC_AGENT: Which would you prefer?  
[01:31] PATIENT_BOT: My phone number is eight zero five, nine nine eight, seven nine one zero.  
[01:47] CLINIC_AGENT: I have your phone number as eight zero five nine nine eight seven nine one zero.  
[01:47] CLINIC_AGENT: and your date of birth as September thirtieth nineteen forty eight.  
[01:51] CLINIC_AGENT: Is that correct?  
[01:52] PATIENT_BOT: Yes, that's correct. So, I'm calling about a refill for my meloxicam. It's fifteen milligrams.  
[02:04] CLINIC_AGENT: I can't proceed further right now.  
[02:06] CLINIC_AGENT: but I can make sure our clinic support team follows up with you.  
[02:10] CLINIC_AGENT: Would you like me to connect you to our patient support team?  
[02:14] PATIENT_BOT: Oh, um, I was hoping to just get the refill sent in. I only have about five days of pills left.  
[02:26] CLINIC_AGENT: I understand you need a refill soon. Since I can't access your record right now, I'll connect you to our patient support team so they can help right away. Please stay on the line.  
[02:35] CLINIC_AGENT: Trust ring you now. Thank you.  
[02:38] PATIENT_BOT: Okay.  
[02:39] CLINIC_AGENT: Hello.  
[02:40] CLINIC_AGENT: You've reached the [redacted] test line. Goodbye.  
[02:44] PATIENT_BOT: Oh, um, hello? I think I got disconnected. I was trying to get a refill for my meloxicam, fifteen milligrams.  
