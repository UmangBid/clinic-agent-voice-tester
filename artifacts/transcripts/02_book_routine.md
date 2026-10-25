# Call 02: book_routine

- Scenario: book_routine, Established patient books a routine knee follow-up
- Goal: Book her routine six-month knee follow-up with her regular orthopedist, preferably a weekday morning next week, and get the details confirmed back.
- Date: 2026-10-23 06:29 UTC
- Duration: 03:32
- Outcome: completed, the patient bot said goodbye and hung up (caller needs to call back later)
- Bot goal status at end: in_progress
- Audio: ../recordings/02_book_routine.mp3 (left: clinic agent, right: patient bot)

> Bot lines repaired by transcribing the bot channel of the recording: the original transcript paired each bot reply with the previous turn, and this call predates the saved chat history. Wording may differ slightly from what was sent to TTS.

## Metrics

- Reply latency p50 / p95: 0.92 s / 1.76 s (10 replies)
- LLM TTFT p50: 0.62 s, TTS first byte p50: 0.24 s, end-of-turn delay p50: 0.00 s
- Turns: 26 (clinic 16, bot 10); ended by: bot
- Overlaps: 0 (0.0 s total); interruptions by clinic agent: 0, by bot: 0
- Dead air over 3 s: 8 (4.1 s at 17 s, 4.8 s at 29 s, 5.8 s at 40 s, 5.4 s at 80 s, 7.4 s at 106 s, 4.5 s at 134 s, 4.8 s at 153 s, 6.2 s at 175 s)

## Transcript

[00:00] CLINIC_AGENT: This call may be recorded for quality and training purposes.  
[00:07] CLINIC_AGENT: Thanks for calling Pivot Point Orthopedics, part of [redacted]. How may I help you today?  
[00:13] PATIENT_BOT: Hi there. I'd like to book a follow-up appointment for my knee, please.  
[00:20] CLINIC_AGENT: I see you're calling from the number we have on file. Am I speaking with Gloria?  
[00:26] PATIENT_BOT: Yes. This is Gloria Wickham.  
[00:34] CLINIC_AGENT: Please provide your date of birth  
[00:36] PATIENT_BOT: It's March fourth nineteen sixty one.  
[00:46] CLINIC_AGENT: You mentioned booking a follow-up appointment for your knee. Just to confirm, is this visit to check on your knee after a previous appointment or treatment?  
[00:57] PATIENT_BOT: Yes. That's right. It's my six month follow-up for osteoarthritis in my right knee. I had a cortisone shot about six months ago.  
[01:06] CLINIC_AGENT: you for sharing that.  
[01:08] CLINIC_AGENT: you have a specific provider you'd like to see for this follow-up?  
[01:11] CLINIC_AGENT: or are you open to any available provider?  
[01:14] PATIENT_BOT: Yes. I'd like to see doctor Patel, please. He's my regular orthopedist.  
[01:24] CLINIC_AGENT: I did not see doctor Patel listed with openings on Friday, October twenty third. Would you like to see another provider  
[01:32] CLINIC_AGENT: such as doctor Kelly Noble or check for doctor Patel on a different date.  
[01:38] PATIENT_BOT: Oh, I can't do Fridays anyway. I was hoping for a weekday morning next week before eleven, if if possible.  
[01:53] CLINIC_AGENT: I did not find openings with doctor Patel on Monday, October twenty sixth. The available providers that day are doctor Kelly Noble and Doobie Hauser. Would you like to book with one of them?  
[02:03] CLINIC_AGENT: or should I check other weekdays for Doctor. Patel?  
[02:07] PATIENT_BOT: Can you check for doctor Patel on Tuesday or Wednesday morning, the twenty seventh or twenty eighth?  
[02:18] CLINIC_AGENT: I checked Tuesday, October twenty seventh, but doctor Patel does not have openings that day. Would you like me to check Wednesday, October twenty eighth for doctor Patel?  
[02:28] PATIENT_BOT: Yes, please. Wednesday, the twenty eighth, if he has anything before eleven.  
[02:37] CLINIC_AGENT: Doctor Patel does not have any openings before eleven on Wednesday, October twenty eighth. Would you like to look at later times that day  
[02:45] CLINIC_AGENT: or check another date for a morning swab.  
[02:48] PATIENT_BOT: Okay. How about Thursday, the twenty ninth then? Still before eleven, if possible.  
[03:01] CLINIC_AGENT: Doctor Patel does not have any openings before eleven on Thursday, October twenty ninth. The earliest available slot is at nine AM, but that is with Dubey Hauser. Would you like to look at that or check another date for Doctor Patel in the morning?  
[03:20] PATIENT_BOT: Oh, I see. Well, I guess I'll just have to call back another time. Thank you for your help. Goodbye.  
