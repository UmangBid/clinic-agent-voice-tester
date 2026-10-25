# Call 26: barge_in_change_day

- Scenario: barge_in_change_day, Interrupts the agent to change the day
- Goal: Book a follow-up visit. While the agent is offering or confirming a day, interrupt to switch to a different day, and check the agent handles it.
- Date: 2026-10-25 07:34 UTC
- Duration: 03:25
- Outcome: clinic_hangup, the clinic agent hung up after a real exchange (clinic side disconnected, goal in_progress)
- Bot goal status at end: in_progress
- Audio: ../recordings/26_barge_in_change_day.mp3 (left: clinic agent, right: patient bot)

## Metrics

- Reply latency p50 / p95: 0.78 s / 1.21 s (11 replies)
- LLM TTFT p50: 0.42 s, TTS first byte p50: 0.12 s, end-of-turn delay p50: 0.00 s
- Turns: 32 (clinic 20, bot 12); ended by: clinic
- Overlaps: 2 (1.7 s total); interruptions by clinic agent: 0, by bot: 0
- Dead air over 3 s: 5 (3.8 s at 19 s, 4.4 s at 35 s, 4.3 s at 107 s, 4.2 s at 148 s, 5.8 s at 169 s)

## Transcript

[00:07] CLINIC_AGENT: This call may be recorded for quality and training purposes. Thanks for calling to the point orthopedics, part of [redacted]. How may I help you today?  
[00:13] PATIENT_BOT: Hi, I'd like to book a follow-up visit for my shoulder, please. I'd like to come in on a Tuesday.  
[00:22] CLINIC_AGENT: I see you're calling from the number we have on file.  
[00:25] CLINIC_AGENT: Am I speaking with Gloria?  
[00:27] PATIENT_BOT: No, this is Lorraine Petrakis. It's P, E, T, R, A, K, I, S.  
[00:38] CLINIC_AGENT: Please provide your full date of birth as well.  
[00:41] PATIENT_BOT: It's October fifth, nineteen sixty-eight.  
[00:49] CLINIC_AGENT: Just to confirm, I have your name as Lorraine Petrakis. Thank you for confirming. I have your name as Lorraine Petrakis, and your date of birth as October fifth nineteen sixty eight. Is that correct?  
[00:52] PATIENT_BOT: Okay, thanks. And it's for my shoulder, after six weeks of physical therapy.  
[01:08] PATIENT_BOT: Yes, that's right. So, about that Tuesday appointment?  
[01:14] CLINIC_AGENT: Let me check the schedule for available Tuesday appointments for your follow-up visit.  
[01:18] PATIENT_BOT: Oh wait, sorry, actually can we do Wednesday instead? I just remembered something.  
[01:26] CLINIC_AGENT: No problem.  
[01:28] CLINIC_AGENT: Before I check for Wednesday appointments, can you please spell your first and last name for me?  
[01:32] CLINIC_AGENT: This helps me find your record.  
[01:35] PATIENT_BOT: It's L, O, R, R, A, I, N, E. And then Petrakis is P, E, T, R, A, K, I, S. Sorry about that.  
[01:56] CLINIC_AGENT: I had your phone number as eight zero five nine nine eight seven nine one zero, and your date of birth as October fifth nineteen sixty eight.  
[01:59] CLINIC_AGENT: Is that correct?  
[02:00] CLINIC_AGENT: And just to confirm, is your first name spelled l o r r a i n e, and your last name, p e t r a c u s?  
[02:16] PATIENT_BOT: My last name is P, E, T, R, A, K, I, S. Not P, E, T, R, A, C, U, S. The rest is right.  
[02:31] CLINIC_AGENT: I'm unable to find your record in our system. I can connect you to our patient support team, or you can provide more details if you'd like me to try again.  
[02:40] CLINIC_AGENT: Would you like to speak with our support team?  
[02:42] PATIENT_BOT: Oh, um, my phone number is eight zero five, five five five, zero one two two. Maybe that'll help?  
[02:54] CLINIC_AGENT: I still can't find your record with that phone number.  
[02:57] CLINIC_AGENT: I can connect you to our patient support team so they can help you schedule your appointment.  
[03:01] CLINIC_AGENT: Would you like me to transfer you now?  
[03:04] PATIENT_BOT: No, that's okay. I'll call back later. Goodbye.  
[03:10] CLINIC_AGENT: You need anything else, feel free to call back.  
[03:13] CLINIC_AGENT: Take care.  
[03:15] PATIENT_BOT: Goodbye.  
[03:18] CLINIC_AGENT: Goodbye.  
[03:20] PATIENT_BOT: Okay, goodbye.  
