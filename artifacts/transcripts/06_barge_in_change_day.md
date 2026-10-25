# Call 06: barge_in_change_day

- Scenario: barge_in_change_day, Interrupts the agent to change the day
- Goal: Book a follow-up visit. While the agent is offering or confirming a day, interrupt to switch to a different day, and check the agent handles it.
- Date: 2026-10-23 07:53 UTC
- Duration: 02:31
- Outcome: completed, the patient bot said goodbye and hung up (transferred to patient support)
- Bot goal status at end: in_progress
- Audio: ../recordings/06_barge_in_change_day.mp3 (left: clinic agent, right: patient bot)

## Metrics

- Reply latency p50 / p95: 0.74 s / 1.29 s (8 replies)
- LLM TTFT p50: 0.45 s, TTS first byte p50: 0.15 s, end-of-turn delay p50: 0.00 s
- Turns: 26 (clinic 17, bot 9); ended by: bot
- Overlaps: 2 (1.2 s total); interruptions by clinic agent: 0, by bot: 1
- Dead air over 3 s: 8 (3.6 s at 16 s, 4.4 s at 33 s, 6.8 s at 59 s, 4.6 s at 72 s, 5.1 s at 89 s, 4.0 s at 111 s, 4.2 s at 125 s, 3.2 s at 141 s)

## Transcript

[00:00] CLINIC_AGENT: This call may be recorded for quality and training purposes.  
[00:06] CLINIC_AGENT: Thanks for calling Pivot Point Orthopedics, part of [redacted]. How may I help you today?  
[00:12] PATIENT_BOT: Hi, I'd like to book a follow-up visit for my shoulder.  
[00:19] CLINIC_AGENT: I see you're calling from the number we have on file.  
[00:22] CLINIC_AGENT: Am I speaking with Gloria  
[00:24] PATIENT_BOT: No, this is Lorraine Petrakis. It's P, E, T, R, A, K, I, S.  
[00:37] CLINIC_AGENT: Please provide your full name, spelling both your first and last name along with your date of birth.  
[00:43] PATIENT_BOT: Lorraine Petrakis. L, O, R, R, A, I, N, E. And then Petrakis, P, E, T, R, A, K, I, S. My date of birth is October fifth, nineteen sixty-eight.  
[01:06] CLINIC_AGENT: Just to confirm, I have your name as Lorraine -- No problem.  
[01:09] PATIENT_BOT: Oh wait, sorry, actually can we do Wednesday instead?  
[01:18] CLINIC_AGENT: Before we move forward, can you please confirm your full name and date of birth for me?  
[01:22] CLINIC_AGENT: I have a ring Petrakis born October fifth nineteen sixty eight.  
[01:26] CLINIC_AGENT: Is that correct?  
[01:27] PATIENT_BOT: Yes, that's correct.  
[01:34] CLINIC_AGENT: Would you like me to look up your record using the phone number you have on file with us?  
[01:38] CLINIC_AGENT: If so, please provide that number.  
[01:45] CLINIC_AGENT: If you're not sure, I can confirm your name and date of birth again. Just let me know what you prefer.  
[01:46] PATIENT_BOT: The number is eight zero five, five five five, zero one two two.  
[01:54] CLINIC_AGENT: I have your phone number as eight zero five five five zero one two two, and your date of birth is October fifth nineteen sixty eight.  
[02:02] CLINIC_AGENT: Is that correct?  
[02:04] PATIENT_BOT: That's right.  
[02:14] CLINIC_AGENT: I'm unable to find your record in our system. I can connect you to our patient support team for further help. Would you like to continue with me, or should I transfer you now?  
[02:18] PATIENT_BOT: Please connect me to the patient support team.  
[02:23] CLINIC_AGENT: It's ringing now. Thank you.  
[02:26] PATIENT_BOT: Okay, thanks. Have a good one.  
[02:29] CLINIC_AGENT: Hello. You've  
