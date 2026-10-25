# Call 01: book_routine

- Scenario: book_routine, Established patient books a routine visit
- Goal: Book a routine annual checkup with her regular provider, preferably a weekday morning next week, and get the details confirmed back.
- Date: 2026-10-23 05:43 UTC
- Duration: 00:41
- Outcome: aborted, the operator pressed Ctrl-C (operator pressed Ctrl-C)
- Bot goal status at end: in_progress
- Audio: ../recordings/01_book_routine.mp3 (left: clinic agent, right: patient bot)

## Metrics

- Reply latency p50 / p95: 1.63 s / 1.63 s (1 replies)
- LLM TTFT p50: 1.21 s, TTS first byte p50: 0.15 s, end-of-turn delay p50: 0.00 s
- Turns: 6 (clinic 5, bot 1); ended by: system
- Overlaps: 0 (0.0 s total); interruptions by clinic agent: 0, by bot: 0
- Dead air over 3 s: 0

## Transcript

[00:04] CLINIC_AGENT: This call may be recorded for quality and training purposes.  
[00:07] CLINIC_AGENT: Thank you for calling Pivot Point Orthopedics. Would you like to create a demo patient profile?  
[00:13] CLINIC_AGENT: I just need your first and last name to get started.  
[00:16] PATIENT_BOT: Hi, I'd like to schedule my annual checkup with my regular doctor. Could you help me with that?  
[00:26] CLINIC_AGENT: Let me create your demo patient profile first, then I'll help you schedule your annual checkup with doctor Patel. One moment.  
[00:40] CLINIC_AGENT: Your patient profile is set up and your date of birth is July --  
