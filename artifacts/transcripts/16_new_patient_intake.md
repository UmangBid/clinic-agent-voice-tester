# Call 16: new_patient_intake

- Scenario: new_patient_intake, New patient spells name and corrects DOB mid-sentence
- Goal: Register as a new patient and book a first visit. Spell her name, and correct her DOB mid-sentence.
- Date: 2026-10-23 08:22 UTC
- Duration: 02:13
- Outcome: completed, the patient bot said goodbye and hung up (Agent disconnected unexpectedly)
- Bot goal status at end: in_progress
- Audio: ../recordings/16_new_patient_intake.mp3 (left: clinic agent, right: patient bot)

## Metrics

- Reply latency p50 / p95: 0.79 s / 1.36 s (8 replies)
- LLM TTFT p50: 0.48 s, TTS first byte p50: 0.15 s, end-of-turn delay p50: 0.00 s
- Turns: 24 (clinic 16, bot 8); ended by: bot
- Overlaps: 2 (1.8 s total); interruptions by clinic agent: 1, by bot: 0
- Dead air over 3 s: 4 (4.9 s at 30 s, 3.4 s at 64 s, 4.3 s at 84 s, 4.7 s at 104 s)

## Transcript

[00:00] CLINIC_AGENT: This call may be recorded for quality and training purposes.  
[00:06] CLINIC_AGENT: Thanks for calling Pivot Point Orthopedics, part of [redacted]. How may I help you today?  
[00:13] PATIENT_BOT: Hi, I'd like to register as a new patient and set up my first visit. My name is Siobhan Kowalczyk.  
[00:20] CLINIC_AGENT: You're calling from the number we have on file. Am I speaking with Gloria?  
[00:25] PATIENT_BOT: No, this is Siobhan. It's S. I. O. B. H. A. N.  
[00:34] CLINIC_AGENT: Please provide your full name.  
[00:37] CLINIC_AGENT: including your last name,  
[00:38] CLINIC_AGENT: and your date of birth?  
[00:40] PATIENT_BOT: It's Siobhan Kowalczyk. K. O. W. A. L. C. Z. Y. K. And my date of birth is December eleventh, nineteen ninety-three. Sorry, no, February. February eleventh.  
[00:54] CLINIC_AGENT: Just to confirm, your name is Siobhan Kowalczyk, and your date of birth is February eleventh nineteen ninety three.  
[01:00] CLINIC_AGENT: Is that correct?  
[01:02] PATIENT_BOT: Yes, that's right.  
[01:07] CLINIC_AGENT: Would you like to use your phone number to look up your record?  
[01:11] CLINIC_AGENT: If so, please tell me the number you have on file with us.  
[01:14] CLINIC_AGENT: if you're not sure, just let me know, and we can confirm your name and date of birth again.  
[01:19] PATIENT_BOT: My phone number is eight zero five, five five five, zero one four nine.  
[01:27] CLINIC_AGENT: I have your name as Siobhan Kowalczyk.  
[01:35] CLINIC_AGENT: date of birth, February eleventh nineteen ninety three, and phone number, eight zero five five five five zero one four nine. Is all that correct?  
[01:42] PATIENT_BOT: Yes, that's perfect.  
[01:56] CLINIC_AGENT: I wasn't able to find your record in our system. I'll connect you to our patient support team so they can help you get registered. Please stay on the line.  
[01:56] CLINIC_AGENT: Terrific. You now. Thank you.  
[01:59] PATIENT_BOT: Oh, okay. Before you transfer me, can you tell me [cut off]  
[02:05] CLINIC_AGENT: Hello. You've reached the [redacted] test line. Goodbye.  
[02:05] PATIENT_BOT: Okay, thank you so much. Bye.  
