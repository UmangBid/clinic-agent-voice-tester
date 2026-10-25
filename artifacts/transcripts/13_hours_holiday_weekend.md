# Call 13: hours_holiday_weekend

- Scenario: hours_holiday_weekend, Hours, a holiday, then a Saturday request
- Goal: Find out the clinic's hours, whether it is open on the next major holiday, and whether she can bring her daughter in on a Saturday.
- Date: 2026-10-23 08:15 UTC
- Duration: 01:20
- Outcome: completed, the patient bot said goodbye and hung up (No Saturday appointments, got weekday info)
- Bot goal status at end: in_progress
- Audio: ../recordings/13_hours_holiday_weekend.mp3 (left: clinic agent, right: patient bot)

## Metrics

- Reply latency p50 / p95: 0.87 s / 0.88 s (4 replies)
- LLM TTFT p50: 0.49 s, TTS first byte p50: 0.15 s, end-of-turn delay p50: 0.00 s
- Turns: 13 (clinic 9, bot 4); ended by: bot
- Overlaps: 0 (0.0 s total); interruptions by clinic agent: 0, by bot: 0
- Dead air over 3 s: 1 (3.3 s at 69 s)

## Transcript

[00:06] CLINIC_AGENT: This call may be recorded for quality and training purposes. Thanks for calling Pivot Point Orthopedics, part of [redacted] -- How may I help you today?  
[00:12] PATIENT_BOT: Hi, what are your hours?  
[00:17] CLINIC_AGENT: Other point orthopedics is open Monday, Tuesday, and Thursday from nine AM to four PM, Wednesday from twelve PM to seven PM, and Friday from nine AM to twelve PM. How else can I help you?  
[00:29] PATIENT_BOT: Okay, so you're not open on weekends at all then? And are you open on Thanksgiving?  
[00:35] CLINIC_AGENT: That's right. We're closed on weekends.  
[00:37] CLINIC_AGENT: For holidays like Thanksgiving, the clinic is usually closed, but if you need to confirm a specific date, I can check for you. Would you like me to look up our schedule for Thanksgiving week?  
[00:47] PATIENT_BOT: Oh, okay. No, that's fine, I assume you're closed then. Can I bring my daughter in on a Saturday, though? She hurt her knee at soccer.  
[00:56] CLINIC_AGENT: We're not open on Saturdays, but we can help your daughter during our weekday hours.  
[01:00] CLINIC_AGENT: Would you like to schedule an appointment for her?  
[01:03] PATIENT_BOT: Oh, okay. So you're not open on Saturdays at all. What about the earliest weekday after school then?  
[01:12] CLINIC_AGENT: We're open until four PM on Monday.  
[01:14] CLINIC_AGENT: Tuesday and Thursday and until seven PM on Wednesday.  
[01:18] CLINIC_AGENT: Would you like it  
