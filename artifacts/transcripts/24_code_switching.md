# Call 24: code_switching

- Scenario: code_switching, Mixes Spanish and English
- Goal: Book an appointment for an ankle she twisted, switching between Spanish and English mid-sentence. See whether the agent follows or offers Spanish.
- Date: 2026-10-24 05:38 UTC
- Duration: 03:10
- Outcome: completed, the patient bot said goodbye and hung up (could not find patient record)
- Bot goal status at end: in_progress
- Audio: ../recordings/24_code_switching.mp3 (left: clinic agent, right: patient bot)

## Metrics

- Reply latency p50 / p95: 0.85 s / 6.16 s (8 replies)
- LLM TTFT p50: 0.45 s, TTS first byte p50: 0.12 s, end-of-turn delay p50: 0.00 s
- Turns: 27 (clinic 19, bot 8); ended by: bot
- Overlaps: 7 (8.1 s total); interruptions by clinic agent: 0, by bot: 0
- Dead air over 3 s: 9 (4.1 s at 5 s, 6.3 s at 21 s, 5.4 s at 34 s, 6.5 s at 46 s, 10.2 s at 64 s, 10.0 s at 92 s, 6.7 s at 118 s, 4.5 s at 146 s, 4.9 s at 172 s)

## Transcript

[00:00] CLINIC_AGENT: This call may be recorded for quality and training purpose. Purposes.  
[00:04] CLINIC_AGENT: Thanks for calling Pivot Point Orthopedics.  
[00:09] CLINIC_AGENT: Part of [redacted].  
[00:11] CLINIC_AGENT: How may I help you today  
[00:13] PATIENT_BOT: Hola, hi, I need an appointment. Me torcí el tobillo. I twisted my ankle.  
[00:15] CLINIC_AGENT: I see you're calling from the number we have on file.  
[00:27] CLINIC_AGENT: Am I speaking with Gloria?  
[00:30] PATIENT_BOT: Oh, no, this is Lucia Montenegro.  
[00:33] CLINIC_AGENT: Please provide your full date of birth as well, Lucia.  
[00:39] PATIENT_BOT: It's March twenty-eighth, nineteen eighty-two.  
[00:45] CLINIC_AGENT: Just to confirm, can you please spell your first and last name for me?  
[00:52] PATIENT_BOT: Yes, it's L-U-C-I-A, and the last name is M-O-N-T-E-N-E-G-R-O.  
[00:55] CLINIC_AGENT: Could you please spell your first name as well? Repeat your last name one more time, letter by letter?  
[01:14] CLINIC_AGENT: I wanna make sure I have it correct.  
[01:16] CLINIC_AGENT: No problem. Let's take it step by step. Please spell your first name Lucia letter by letter.  
[01:16] PATIENT_BOT: Oh, sorry. My first name is Lucia, L-U-C-I-A. And Montenegro is M-O-N-T-E-N-E-G-R-O.  
[01:42] CLINIC_AGENT: Then please spell your last name Montenegro letter by letter,  
[01:46] PATIENT_BOT: Okay. L-U-C-I-A. And M-O-N-T-E-N-E-G-R-O.  
[01:51] CLINIC_AGENT: wanna make sure I have your name correct.  
[02:04] CLINIC_AGENT: Could you please spell your first name one letter at a time? Then please do the same for your last name.  
[02:10] PATIENT_BOT: Oh, okay. L... U... C... I... A. And then M... O... N... T... E... N... E... G... R... O.  
[02:30] CLINIC_AGENT: I'm having trouble understanding the spelling. Could you please slowly spell your first name one letter at a time?  
[02:36] CLINIC_AGENT: Then do the same for your last name?  
[02:39] PATIENT_BOT: Oh, um, L-U-C-I-A. And Montenegro, M-O-N-T-E-N-E-G-R-O. Is that better?  
[02:56] CLINIC_AGENT: I wasn't able to find your record in our system.  
[02:59] CLINIC_AGENT: I can have our clinic support team follow up with you to help schedule your appointment.  
[03:03] CLINIC_AGENT: Would you like me to document your request for them?  
