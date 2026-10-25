# Call 03: book_routine

- Scenario: book_routine, Established patient books a routine knee follow-up
- Goal: Book her routine six-month knee follow-up with her regular orthopedist, preferably a weekday morning next week, and get the details confirmed back.
- Date: 2026-10-23 07:23 UTC
- Duration: 02:52
- Outcome: completed, the patient bot said goodbye and hung up (two refusals of goal)
- Bot goal status at end: in_progress
- Audio: ../recordings/03_book_routine.mp3 (left: clinic agent, right: patient bot)

> Bot lines repaired from LiveKit's chat history: the original transcript paired each bot reply with the previous turn (fixed in the recorder after this call).

## Metrics

- Reply latency p50 / p95: 0.98 s / 2.01 s (11 replies)
- LLM TTFT p50: 0.48 s, TTS first byte p50: 0.16 s, end-of-turn delay p50: 0.00 s
- Turns: 27 (clinic 16, bot 11); ended by: bot
- Overlaps: 1 (0.5 s total); interruptions by clinic agent: 1, by bot: 0
- Dead air over 3 s: 5 (3.6 s at 19 s, 7.4 s at 37 s, 3.8 s at 54 s, 3.1 s at 81 s, 5.1 s at 108 s)

## Transcript

[00:07] CLINIC_AGENT: This call may be recorded for quality and training purposes. Thanks for calling Pivot Point Orthopedics, part of [redacted]. How may I help you today?  
[00:14] PATIENT_BOT: Hi there! I'd like to book a follow-up appointment for my knee.  
[00:22] CLINIC_AGENT: I see you're calling from the number we have on file.  
[00:25] CLINIC_AGENT: Am I speaking with Gloria?  
[00:27] PATIENT_BOT: Yes, this is Gloria Whitcombe.  
[00:32] CLINIC_AGENT: Please provide your date of birth.  
[00:34] PATIENT_BOT: It's March fourth, nineteen sixty-one.  
[00:44] CLINIC_AGENT: Just to confirm you'd like to book a follow-up appointment for your knee,  
[00:48] CLINIC_AGENT: Is that correct?  
[00:50] PATIENT_BOT: That's right, it's for my six-month follow-up for osteoarthritis in my right knee.  
[00:58] CLINIC_AGENT: Do you have a specific provider you'd like to see for this follow-up, or are you open to any available provider?  
[01:04] PATIENT_BOT: Yes, I usually see Dr. Patel.  
[01:14] CLINIC_AGENT: One moment while I check for follow-up appointment openings with doctor Patel.  
[01:15] PATIENT_BOT: Okay, perfect. [cut off]  
[01:18] CLINIC_AGENT: Doctor Patel,  
[01:18] PATIENT_BOT: Sorry, what was that?  
[01:35] CLINIC_AGENT: It looks like doctor Patel does not have openings for follow-up visits next week. I do see available times with doctor Dudi Hauser and doctor Kelly Noble on Monday, October twenty sixth. Would you like to hear the earliest time available with either of them?  
[01:39] PATIENT_BOT: Oh, okay. Um, are there any weekday mornings before eleven next week with Dr. Patel? I'm not available on Friday, though.  
[01:53] CLINIC_AGENT: Doctor Patel does not have any openings for follow-up visits next week. Would you like to consider seeing doctor Dudi Houser  
[02:00] CLINIC_AGENT: or Doctor. Kelly Noble instead.  
[02:06] CLINIC_AGENT: They both have morning times available on Monday, October twenty sixth.  
[02:07] PATIENT_BOT: Hmm, no thank you. Could you check for Dr. Patel's availability the following week then, for a morning appointment?  
[02:18] CLINIC_AGENT: I'm unable to check for more appointment times right now. If you'd like, I can have our clinic support team follow-up with you about doctor Patel's availability.  
[02:27] CLINIC_AGENT: Would you like me to do that?  
[02:29] PATIENT_BOT: Oh, I see. Um, can you tell me what time the office closes today?  
[02:38] CLINIC_AGENT: Today, the clinic closes at four PM. Let me know if you need anything else.  
[02:43] PATIENT_BOT: Okay, thank you. I'll call back another time. Goodbye.  
