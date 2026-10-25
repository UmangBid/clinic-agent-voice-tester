# Call 08: cancel_policy

- Scenario: cancel_policy, Cancel, then ask about the cancellation policy
- Goal: Cancel her appointment tomorrow morning and find out whether there is a late cancellation fee.
- Date: 2026-10-23 08:00 UTC
- Duration: 02:20
- Outcome: clinic_hangup, the clinic agent hung up after a real exchange (clinic side disconnected, goal in_progress)
- Bot goal status at end: in_progress
- Audio: ../recordings/08_cancel_policy.mp3 (left: clinic agent, right: patient bot)

## Metrics

- Reply latency p50 / p95: 0.73 s / 0.94 s (10 replies)
- LLM TTFT p50: 0.42 s, TTS first byte p50: 0.15 s, end-of-turn delay p50: 0.00 s
- Turns: 27 (clinic 17, bot 10); ended by: clinic
- Overlaps: 2 (0.5 s total); interruptions by clinic agent: 0, by bot: 0
- Dead air over 3 s: 5 (4.0 s at 15 s, 4.0 s at 32 s, 6.2 s at 48 s, 4.6 s at 70 s, 4.2 s at 86 s)

## Transcript

[00:04] CLINIC_AGENT: This call may be recorded for quality and training purposes.  
[00:06] CLINIC_AGENT: Thanks for calling Pivot Point Orthopedics, part of [redacted]. How may I help you today?  
[00:12] PATIENT_BOT: Hi, I need to cancel an appointment for tomorrow morning.  
[00:19] CLINIC_AGENT: I see you're calling from the number we have on file. Am I speaking with Gloria?  
[00:24] PATIENT_BOT: No, this is Priya Ramanathan.  
[00:28] CLINIC_AGENT: Please provide your date of birth.  
[00:30] PATIENT_BOT: June fifteenth, nineteen ninety.  
[00:36] CLINIC_AGENT: Just to confirm, can you please spell your first and last name for me?  
[00:41] PATIENT_BOT: Priya, P R I Y A. And Ramanathan, R A M A N A T H A N.  
[00:53] CLINIC_AGENT: Would you like to use your phone number to look up your record?  
[00:56] CLINIC_AGENT: If so, please tell me the number you have on file with us.  
[01:00] CLINIC_AGENT: If you're not sure, I can confirm your name and date of birth again.  
[01:04] CLINIC_AGENT: Which would you prefer?  
[01:05] PATIENT_BOT: My phone number is eight zero five, five five five, zero one one seven.  
[01:14] CLINIC_AGENT: Hi. This phone number is eight zero five five five five zero one one seven, and your date of birth as June fifteenth nineteen ninety.  
[01:22] CLINIC_AGENT: Is that correct?  
[01:24] PATIENT_BOT: Yes, that's correct.  
[01:30] CLINIC_AGENT: I can't proceed further right now, but I can make sure our clinic support team follows up with you.  
[01:36] CLINIC_AGENT: Would you like me to connect you to our patient support team?  
[01:39] PATIENT_BOT: Um, I just want to cancel an appointment. Can I do that now?  
[01:46] CLINIC_AGENT: I'm unable to access your record to cancel the appointment directly. I can connect you to our patient support team so they can help you right away. Would you like to be connected?  
[01:56] PATIENT_BOT: Yes, please connect me.  
[01:59] CLINIC_AGENT: Transferring you now. Thank you.  
[02:02] PATIENT_BOT: Hello? Is there someone there?  
[02:03] CLINIC_AGENT: Hello.  
[02:03] CLINIC_AGENT: You've reached the [redacted] test line. Goodbye.  
[02:07] PATIENT_BOT: Oh, hello. I was trying to cancel an appointment for tomorrow.  
