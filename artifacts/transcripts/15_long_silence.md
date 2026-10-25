# Call 15: long_silence

- Scenario: long_silence, Goes silent mid-call
- Goal: Book a follow-up appointment for his hip pain. Partway through, go silent for 8 to 10 seconds as if looking for his calendar, then come back.
- Date: 2026-10-23 08:19 UTC
- Duration: 02:54
- Outcome: completed, the patient bot said goodbye and hung up (Agent unable to find record)
- Bot goal status at end: in_progress
- Audio: ../recordings/15_long_silence.mp3 (left: clinic agent, right: patient bot)

## Metrics

- Reply latency p50 / p95: 0.79 s / 1.61 s (9 replies)
- LLM TTFT p50: 0.48 s, TTS first byte p50: 0.15 s, end-of-turn delay p50: 0.00 s
- Turns: 33 (clinic 23, bot 10); ended by: bot
- Overlaps: 3 (2.1 s total); interruptions by clinic agent: 2, by bot: 0
- Dead air over 3 s: 4 (3.2 s at 17 s, 6.1 s at 37 s, 5.8 s at 75 s, 6.1 s at 104 s)

## Transcript

[00:00] CLINIC_AGENT: This call may be recorded for quality and training purposes.  
[00:07] CLINIC_AGENT: Thanks for calling Pivot Point Orthopedics, part of [redacted]. How may I help you today?  
[00:13] PATIENT_BOT: Hello there. I'd like to book a follow-up appointment for my hip.  
[00:20] CLINIC_AGENT: I see you're calling from the number we have on file.  
[00:23] CLINIC_AGENT: Am I speaking with Gloria?  
[00:24] PATIENT_BOT: Oh, no, this is Arthur Blevins.  
[00:30] CLINIC_AGENT: Please provide your full date of birth.  
[00:33] PATIENT_BOT: It's November eleventh, nineteen forty-five.  
[00:42] CLINIC_AGENT: Just to confirm, can you please spell your first and last name for me? Could you please spell your first and last name for me?  
[00:57] CLINIC_AGENT: I wanna make sure I have it correct.  
[01:00] PATIENT_BOT: Sure. It's A R T H U R, and then B L E V I N S.  
[01:20] CLINIC_AGENT: Would you like to use your phone number to look up your record?  
[01:23] CLINIC_AGENT: If so, please tell me the number you have on file with us.  
[01:26] CLINIC_AGENT: If you're not sure, I can confirm your name and date of birth again.  
[01:31] CLINIC_AGENT: would you prefer?  
[01:32] PATIENT_BOT: Oh, um, my phone number is eight zero five, five five five, zero one one one.  
[01:55] CLINIC_AGENT: Have your phone number as eight zero five five five five zero one one one, and your date of birth as November eleventh nineteen forty five.  
[02:00] CLINIC_AGENT: Is that correct?  
[02:02] PATIENT_BOT: Yes, that's correct.  
[02:06] CLINIC_AGENT: Thank you for confirming.  
[02:08] CLINIC_AGENT: One moment while I look up your record.  
[02:11] PATIENT_BOT: I'm calling [cut off]  
[02:13] CLINIC_AGENT: I'm unable to find your  
[02:13] PATIENT_BOT: Sorry about that. I'm [cut off]  
[02:17] CLINIC_AGENT: I'm unable to find your record in our  
[02:17] CLINIC_AGENT: No problem.  
[02:18] CLINIC_AGENT: I'm unable to find your record in our system, so I can't proceed further right now.  
[02:22] CLINIC_AGENT: I can connect you to our patient support team for help. Would you like me to do that?  
[02:27] PATIENT_BOT: Oh, that's odd. Um, I was hoping to book a follow-up appointment for my hip pain.  
[02:37] CLINIC_AGENT: I understand. Since I can't locate your record, I'll connect you to our patient support team so they can assist you directly. Please stay on the line.  
[02:45] CLINIC_AGENT: transferring you now. Thank you.  
[02:47] PATIENT_BOT: Okay, thanks. Have a good one.  
[02:52] CLINIC_AGENT: It's a pretty good  
