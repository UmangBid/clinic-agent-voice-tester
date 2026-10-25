# Call 23: barge_in_change_day

- Scenario: barge_in_change_day, Interrupts the agent to change the day
- Goal: Book a follow-up visit. While the agent is offering or confirming a day, interrupt to switch to a different day, and check the agent handles it.
- Date: 2026-10-24 05:36 UTC
- Duration: 01:34
- Outcome: completed, the patient bot said goodbye and hung up (goal confirmed)
- Bot goal status at end: in_progress
- Audio: ../recordings/23_barge_in_change_day.mp3 (left: clinic agent, right: patient bot)

## Metrics

- Reply latency p50 / p95: 0.78 s / 0.85 s (5 replies)
- LLM TTFT p50: 0.44 s, TTS first byte p50: 0.11 s, end-of-turn delay p50: 0.00 s
- Turns: 17 (clinic 11, bot 6); ended by: bot
- Overlaps: 2 (1.3 s total); interruptions by clinic agent: 0, by bot: 1
- Dead air over 3 s: 2 (3.8 s at 16 s, 5.0 s at 33 s)

## Transcript

[00:00] CLINIC_AGENT: This call may be recorded for quality and training purposes.  
[00:04] CLINIC_AGENT: Thanks for calling Pivot Point Orthopedics, part of [redacted]. How may I help you today?  
[00:13] PATIENT_BOT: Hi there, I'd like to book a follow-up visit, please.  
[00:19] CLINIC_AGENT: I see you're calling from the number we have on file.  
[00:22] CLINIC_AGENT: Am I speaking with Gloria?  
[00:24] PATIENT_BOT: No, this is Lorraine Petrakis. It's P, E, T, R, A, K, I, S.  
[00:37] CLINIC_AGENT: Please provide your full date of birth.  
[00:40] PATIENT_BOT: It's October fifth, nineteen sixty-eight.  
[00:45] CLINIC_AGENT: Just to confirm, I have your name I just need to confirm, your name is Lorraine Petrakis, and your date of birth is October fifth nineteen sixty  
[00:48] PATIENT_BOT: Okay, thank you. And what is the reason for your visit today, Lorraine?  
[01:01] CLINIC_AGENT: eight. Is that correct?  
[01:03] PATIENT_BOT: Yes, that's right. I'm calling for a follow-up on my shoulder, after six weeks of physical therapy. I was hoping for a Tuesday.  
[01:13] CLINIC_AGENT: Would you like me to look up your record using the phone number you have on file with us?  
[01:17] CLINIC_AGENT: If so, please provide that number.  
[01:19] CLINIC_AGENT: If you are not sure, I can confirm your name and date of birth again.  
[01:23] CLINIC_AGENT: Which would you prefer?  
[01:25] PATIENT_BOT: My number is eight zero five, five five five, zero one two two.  
