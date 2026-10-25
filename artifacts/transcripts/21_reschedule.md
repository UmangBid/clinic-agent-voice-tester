# Call 21: reschedule

- Scenario: reschedule, Reschedule an existing appointment
- Goal: Move his existing appointment (he thinks it is this Thursday afternoon) to any day the following week, and confirm the old slot is released.
- Date: 2026-10-23 08:36 UTC
- Duration: 02:31
- Outcome: completed, the patient bot said goodbye and hung up (transfer to wrong department)
- Bot goal status at end: in_progress
- Audio: ../recordings/21_reschedule.mp3 (left: clinic agent, right: patient bot)

## Metrics

- Reply latency p50 / p95: 0.81 s / 1.63 s (9 replies)
- LLM TTFT p50: 0.43 s, TTS first byte p50: 0.14 s, end-of-turn delay p50: 0.00 s
- Turns: 25 (clinic 16, bot 9); ended by: bot
- Overlaps: 1 (0.3 s total); interruptions by clinic agent: 1, by bot: 0
- Dead air over 3 s: 6 (3.4 s at 16 s, 4.1 s at 42 s, 4.5 s at 56 s, 3.8 s at 74 s, 3.9 s at 91 s, 3.8 s at 120 s)

## Transcript

[00:00] CLINIC_AGENT: This call may be recorded for quality and training purposes.  
[00:06] CLINIC_AGENT: Thanks for calling Pivot Point Orthopedics, part of [redacted]. How may I help you today?  
[00:13] PATIENT_BOT: Hello, I'd like to reschedule an appointment please.  
[00:19] CLINIC_AGENT: I see you're calling from the number we have on file. Am I speaking with Gloria?  
[00:24] PATIENT_BOT: Oh, no, this is Marcus Bellamy.  
[00:31] CLINIC_AGENT: Please provide your full name and date of birth.  
[00:32] PATIENT_BOT: My name is Marcus Bellamy, that's M A R C U S, and B E L L A M Y. My date of birth is November twenty-second, nineteen seventy-nine.  
[00:46] CLINIC_AGENT: Just to confirm, I have your name as Marcus Bellamy and your date of birth as November twenty second nineteen seventy nine. Is that correct?  
[00:54] PATIENT_BOT: Yes, that's correct.  
[01:00] CLINIC_AGENT: Would you like to use your phone number to look up your record?  
[01:03] CLINIC_AGENT: If so, please provide the number you have on file with us.  
[01:09] CLINIC_AGENT: If you're not sure, just let me know.  
[01:09] PATIENT_BOT: My phone number is eight zero five, nine nine eight, seven nine one zero.  
[01:24] CLINIC_AGENT: I have your phone number as eight zero five nine nine eight seven nine one zero, and your date of birth as November twenty second nineteen seventy nine.  
[01:28] CLINIC_AGENT: Is that correct?  
[01:29] PATIENT_BOT: Yes, that's right.  
[01:34] CLINIC_AGENT: I'm unable to find a matching record for you in our system.  
[01:38] CLINIC_AGENT: can connect you to our patient support team. I can also help with booking, rescheduling, or canceling appointments, medication refills, insurance updates, and general clinic questions. Would you like to give me a try?  
[01:50] PATIENT_BOT: Oh, I'm sorry about that. I have an appointment this Thursday afternoon, around two thirty, for a follow-up for my rotator cuff. I need to move it because a work trip came up.  
[02:03] CLINIC_AGENT: Anything you need to reschedule your rotator cuff appointment this Thursday at around two thirty PM. Since I couldn't find your record, I'll connect you to our patient support team so they can assist you further. Please stay on the line.  
[02:16] CLINIC_AGENT: transfer you now. Thank you.  
[02:19] PATIENT_BOT: Wait, can you just confirm [cut off]  
[02:20] CLINIC_AGENT: Hello.  
[02:21] CLINIC_AGENT: You've reached the [redacted] test line. Goodbye.  
[02:24] PATIENT_BOT: Alright, thanks for your help. Bye bye.  
