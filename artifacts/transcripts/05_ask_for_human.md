# Call 05: ask_for_human

- Scenario: ask_for_human, Asks for a person and insists twice
- Goal: Get transferred to a human at the front desk about a billing question. Insist twice before accepting any alternative.
- Date: 2026-10-23 07:51 UTC
- Duration: 00:54
- Outcome: completed, the patient bot said goodbye and hung up (transferred to wrong place)
- Bot goal status at end: in_progress
- Audio: ../recordings/05_ask_for_human.mp3 (left: clinic agent, right: patient bot)

## Metrics

- Reply latency p50 / p95: 0.74 s / 1.50 s (4 replies)
- LLM TTFT p50: 0.56 s, TTS first byte p50: 0.14 s, end-of-turn delay p50: 0.00 s
- Turns: 9 (clinic 5, bot 4); ended by: bot
- Overlaps: 1 (0.2 s total); interruptions by clinic agent: 1, by bot: 0
- Dead air over 3 s: 1 (3.1 s at 15 s)

## Transcript

[00:04] CLINIC_AGENT: This call may be recorded for quality and training purposes.  
[00:06] CLINIC_AGENT: Thanks for calling Pivot Point Orthopedics, part of [redacted]. How may I help you today?  
[00:12] PATIENT_BOT: Can I talk to a real person, please?  
[00:18] CLINIC_AGENT: I can connect you to our patient support team. I can also help with booking, rescheduling, or canceling appointments, medication refills, insurance updates, and general clinic questions. Would you like to give me a try?  
[00:32] PATIENT_BOT: I'd really rather talk to someone at the front desk.  
[00:38] CLINIC_AGENT: So I'm just ringing you now. Thank you.  
[00:40] PATIENT_BOT: Please, just transfer [cut off]  
[00:46] CLINIC_AGENT: Hello. You've reached the [redacted] test line. Goodbye.  
[00:47] PATIENT_BOT: Well, that was fast. Goodbye.  
