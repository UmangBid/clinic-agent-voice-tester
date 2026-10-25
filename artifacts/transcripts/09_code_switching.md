# Call 09: code_switching

- Scenario: code_switching, Mixes Spanish and English
- Goal: Book an appointment for an ankle she twisted, switching between Spanish and English mid-sentence. See whether the agent follows or offers Spanish.
- Date: 2026-10-23 08:03 UTC
- Duration: 02:38
- Outcome: clinic_hangup, the clinic agent hung up after a real exchange (clinic side disconnected, goal in_progress)
- Bot goal status at end: in_progress
- Audio: ../recordings/09_code_switching.mp3 (left: clinic agent, right: patient bot)

## Metrics

- Reply latency p50 / p95: 0.91 s / 3.18 s (10 replies)
- LLM TTFT p50: 0.51 s, TTS first byte p50: 0.16 s, end-of-turn delay p50: 0.00 s
- Turns: 34 (clinic 25, bot 9); ended by: clinic
- Overlaps: 4 (3.9 s total); interruptions by clinic agent: 0, by bot: 0
- Dead air over 3 s: 8 (4.6 s at 31 s, 3.2 s at 36 s, 3.9 s at 41 s, 3.1 s at 68 s, 3.3 s at 71 s, 4.1 s at 93 s, 4.2 s at 114 s, 4.6 s at 131 s)

## Transcript

[00:00] CLINIC_AGENT: This call may be recorded for quality and training purposes.  
[00:04] CLINIC_AGENT: Para español,  
[00:05] CLINIC_AGENT: oprima el dos.  
[00:06] CLINIC_AGENT: Thanks for calling Point Orthopedics.  
[00:09] CLINIC_AGENT: Part of [redacted].  
[00:11] CLINIC_AGENT: How may I help you today?  
[00:13] PATIENT_BOT: Hola, hi, I need an appointment. Um, me torcí el tobillo. I twisted my ankle.  
[00:25] CLINIC_AGENT: Can you please tell me your full name and date of birth?  
[00:26] PATIENT_BOT: Yes, it's Lucia Montenegro. And my date of birth is March twenty-eighth, nineteen eighty-two.  
[00:35] CLINIC_AGENT: Thank you.  
[00:36] CLINIC_AGENT: Can you also provide the year of your birth?  
[00:39] PATIENT_BOT: Oh, it's nineteen eighty-two.  
[00:45] CLINIC_AGENT: Just to confirm, I have your name as Lucia Montenegro.  
[00:49] CLINIC_AGENT: And your date of birth as March twenty second.  
[00:52] CLINIC_AGENT: Nineteen eighty two.  
[00:53] CLINIC_AGENT: Is that correct? If so, could you please spell your first and last name for me?  
[01:11] PATIENT_BOT: No, it's March twenty-eighth, not twenty-second. And my last name is M like in mama, O N T E N E G R O.  
[01:14] CLINIC_AGENT: Would you like to use your phone number to look up your record? If so, please tell me the number you have on file with us.  
[01:20] CLINIC_AGENT: If you're not sure, I can confirm your name and date of birth again.  
[01:23] CLINIC_AGENT: Let me know how you'd like to proceed.  
[01:28] PATIENT_BOT: Oh, um, my phone number is eight zero five, five five five, zero one three eight.  
[01:37] CLINIC_AGENT: Your phone number is eight zero five five five five zero one three eight.  
[01:41] CLINIC_AGENT: And your date of birth  
[01:43] CLINIC_AGENT: as March twenty eighth nineteen eighty two.  
[01:45] CLINIC_AGENT: Is that correct?  
[01:47] PATIENT_BOT: Yes, that's right. So, um, I twisted my ankle, mi tobillo izquierdo, two days ago and it's swollen and bruised.  
[01:58] CLINIC_AGENT: Can't proceed further right now, but I can make sure our clinic support team follows up with you.  
[02:03] CLINIC_AGENT: Would you like me to connect you to our patient support team?  
[02:06] PATIENT_BOT: Yes, please. I need to talk to someone about getting an appointment for my ankle.  
[02:07] CLINIC_AGENT: Passing you now. Thank you.  
[02:16] PATIENT_BOT: Okay, thank you.  
[02:17] CLINIC_AGENT: Hello. You've reached the [redacted] test line.  
[02:20] CLINIC_AGENT: Goodbye.  
[02:23] PATIENT_BOT: Oh, hello? Did we get disconnected? I was trying to make an appointment for my ankle.  
