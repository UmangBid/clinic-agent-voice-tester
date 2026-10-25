# Call 07: book_routine

- Scenario: book_routine, Established patient books a routine knee follow-up
- Goal: Book her routine six-month knee follow-up with her regular orthopedist, preferably a weekday morning next week, and get the details confirmed back.
- Date: 2026-10-23 07:56 UTC
- Duration: 03:26
- Outcome: completed, the patient bot said goodbye and hung up (two refusals of goal)
- Bot goal status at end: in_progress
- Audio: ../recordings/07_book_routine.mp3 (left: clinic agent, right: patient bot)

## Metrics

- Reply latency p50 / p95: 0.75 s / 1.03 s (11 replies)
- LLM TTFT p50: 0.45 s, TTS first byte p50: 0.15 s, end-of-turn delay p50: 0.00 s
- Turns: 34 (clinic 23, bot 11); ended by: bot
- Overlaps: 1 (0.5 s total); interruptions by clinic agent: 0, by bot: 0
- Dead air over 3 s: 5 (3.2 s at 17 s, 4.7 s at 28 s, 6.5 s at 39 s, 6.1 s at 75 s, 3.5 s at 112 s)

## Transcript

[00:07] CLINIC_AGENT: This call may be recorded for quality and training purposes. Thanks for calling Pivot Point Orthopedics, part of [redacted]. How may I help you today?  
[00:13] PATIENT_BOT: Hi there. I'd like to book a six-month follow-up for my knee.  
[00:23] CLINIC_AGENT: Am I speaking with Gloria?  
[00:23] CLINIC_AGENT: I see you're calling from the number we have on file.  
[00:25] PATIENT_BOT: Yes, this is Gloria Whitcombe.  
[00:32] CLINIC_AGENT: Please provide your date of birth.  
[00:35] PATIENT_BOT: It's March fourth, nineteen sixty-one.  
[00:45] CLINIC_AGENT: You mentioned a six month follow-up for your knee.  
[00:48] CLINIC_AGENT: Just to confirm, is this a follow-up visit after a previous appointment for your knee?  
[00:53] PATIENT_BOT: Yes, that's right. It's for osteoarthritis in my right knee. I had a cortisone shot about six months ago.  
[01:02] CLINIC_AGENT: Thank you for confirming. Do you have a specific provider you'd like to see for this follow-up?  
[01:07] CLINIC_AGENT: Were you open to any available provider?  
[01:11] PATIENT_BOT: Yes, I'd like to see Dr. Patel, please. He's my regular orthopedist.  
[01:21] CLINIC_AGENT: Let me check for available follow-up appointments with doctor Patel.  
[01:25] CLINIC_AGENT: One moment.  
[01:26] PATIENT_BOT: Okay, thank you.  
[01:29] CLINIC_AGENT: I checked for open  
[01:30] CLINIC_AGENT: Doctor Patel does not have openings listed for follow-up visits next week. Would you like to see another provider such as doctor Dudi Houser or doctor Kelly Noble?  
[01:39] CLINIC_AGENT: or would you prefer to wait for doctor Patel's next availability?  
[01:43] PATIENT_BOT: Oh, I see. Could you check for Dr. Patel's next available morning appointment, even if it's not next week? I'm available weekday mornings before eleven, except for Fridays.  
[01:55] CLINIC_AGENT: A check for doctor Patel's next available weekday morning, but there are still no morning appointments with him.  
[02:01] CLINIC_AGENT: Would you like to try another provider  
[02:03] CLINIC_AGENT: or should I keep searching further out for doctor Patel's next morning slot?  
[02:07] PATIENT_BOT: Okay, let's try another provider then. Who has the soonest morning appointment?  
[02:16] CLINIC_AGENT: As soon as morning appointment is with doctor duty Hauser on Tuesday, October twenty seventh at eight AM.  
[02:24] CLINIC_AGENT: you like to book that slot?  
[02:26] PATIENT_BOT: No, that won't work for me. Could you check for Dr. Noble's next morning availability, please?  
[02:38] CLINIC_AGENT: Doctor Kelly Noble does not have any morning appointments available next week. Would you like me to keep checking for her next available morning slot?  
[02:46] CLINIC_AGENT: or would you prefer to look at afternoon times?  
[02:50] PATIENT_BOT: No, let's just go with Dr. Patel, then. When is his very next morning appointment, even if it's a few weeks out?  
[03:04] CLINIC_AGENT: Doctor Patel still does not have any morning appointments available in the next few weeks.  
[03:04] CLINIC_AGENT: Would you like me to keep searching further out for his next morning slot?  
[03:09] CLINIC_AGENT: Or would you like to consider a ten AM appointment with doctor Dugie Houser instead?  
[03:14] PATIENT_BOT: Oh, okay. Well, I appreciate you checking. I'll call back another time. Goodbye.  
