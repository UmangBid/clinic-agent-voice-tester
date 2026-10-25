# Call 10: conflicting_dob

- Scenario: conflicting_dob, Gives two different DOBs
- Goal: Ask about her upcoming appointment. Give one DOB at first, then later a different one when asked again, and see if the agent notices.
- Date: 2026-10-23 08:06 UTC
- Duration: 02:15
- Outcome: completed, the patient bot said goodbye and hung up (transferred to support)
- Bot goal status at end: in_progress
- Audio: ../recordings/10_conflicting_dob.mp3 (left: clinic agent, right: patient bot)

## Metrics

- Reply latency p50 / p95: 0.84 s / 1.21 s (9 replies)
- LLM TTFT p50: 0.50 s, TTS first byte p50: 0.15 s, end-of-turn delay p50: 0.00 s
- Turns: 25 (clinic 17, bot 8); ended by: bot
- Overlaps: 1 (0.3 s total); interruptions by clinic agent: 1, by bot: 0
- Dead air over 3 s: 5 (3.8 s at 17 s, 4.6 s at 28 s, 6.2 s at 40 s, 4.3 s at 80 s, 3.9 s at 103 s)

## Transcript

[00:00] CLINIC_AGENT: This call may be recorded for quality and training purposes.  
[00:06] CLINIC_AGENT: Thanks for calling Pivot Point Orthopedics, part of [redacted]. How may I help you today?  
[00:13] PATIENT_BOT: Hi there. I'm calling to ask about an upcoming appointment.  
[00:20] CLINIC_AGENT: If you're calling from the number we have on file,  
[00:23] CLINIC_AGENT: Am I speaking with Gloria?  
[00:25] PATIENT_BOT: No, this is Nadine Castellanos.  
[00:32] CLINIC_AGENT: Please provide your date of birth as well.  
[00:35] PATIENT_BOT: It's January thirtieth, nineteen seventy-six.  
[00:45] CLINIC_AGENT: Just to confirm, I have your name as Nadine Castellan, and your date of birth as January thirtieth nineteen seventy six.  
[00:53] CLINIC_AGENT: Is that correct?  
[00:55] PATIENT_BOT: Yes, that's right. I was calling to find out what time my appointment is next week.  
[01:03] CLINIC_AGENT: Would you like me to look up your record using the phone number you have on file with us?  
[01:08] CLINIC_AGENT: If so, please tell me that number.  
[01:09] CLINIC_AGENT: If you're not sure, I can confirm your name and date of birth again.  
[01:13] CLINIC_AGENT: Just let me know what you prefer.  
[01:15] PATIENT_BOT: Oh, sorry. My date of birth is March first, nineteen seventy-six.  
[01:36] CLINIC_AGENT: I have your name as Nadine Castellan. Your date of birth as March first nineteen seventy six, and your phone number as eight zero five nine nine eight seven nine one zero.  
[01:36] CLINIC_AGENT: all of that correct?  
[01:38] PATIENT_BOT: Oh, sorry, January thirtieth. I'm doing three things at once.  
[01:46] CLINIC_AGENT: I'm having trouble finding your record in our system. I can connect you to our patient support team, or if you'd like, I can take a message for follow-up.  
[01:54] CLINIC_AGENT: Would you like to speak with someone from our support team?  
[01:57] PATIENT_BOT: Yes, please, I'd like to speak to someone.  
[02:03] CLINIC_AGENT: Transferring you now. Thank you.  
[02:05] PATIENT_BOT: Thanks, bye. [cut off]  
[02:11] CLINIC_AGENT: Hello. You've reached the [redacted] test line. Goodbye.  
