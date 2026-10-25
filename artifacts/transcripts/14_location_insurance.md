# Call 14: location_insurance

- Scenario: location_insurance, Address, parking and Aetna
- Goal: Get the clinic's address, where to park, and whether they take Aetna.
- Date: 2026-10-23 08:17 UTC
- Duration: 01:36
- Outcome: completed, the patient bot said goodbye and hung up (goal confirmed)
- Bot goal status at end: in_progress
- Audio: ../recordings/14_location_insurance.mp3 (left: clinic agent, right: patient bot)

## Metrics

- Reply latency p50 / p95: 0.96 s / 1.23 s (5 replies)
- LLM TTFT p50: 0.48 s, TTS first byte p50: 0.15 s, end-of-turn delay p50: 0.00 s
- Turns: 11 (clinic 6, bot 5); ended by: bot
- Overlaps: 0 (0.0 s total); interruptions by clinic agent: 0, by bot: 0
- Dead air over 3 s: 1 (3.5 s at 20 s)

## Transcript

[00:06] CLINIC_AGENT: This call may be recorded for quality and training purposes. Thanks for calling Tivic Point Orthopedics, part of [redacted]. How may I help you today?  
[00:13] PATIENT_BOT: Hello there. I'm new to town and looking for an orthopedic clinic. I was hoping you could give me your address.  
[00:23] CLINIC_AGENT: Pivot Point Orthopedics is a comprehensive orthopedic clinic for joints, muscle, and bone care. Our address is one two three four Recovery Way, suite two hundred, Austin. Would you like more information about our services or providers?  
[00:38] PATIENT_BOT: Okay, so that's one two three four Recovery Way, suite two hundred, in Austin. Is there parking there at the clinic?  
[00:48] CLINIC_AGENT: Yes.  
[00:53] CLINIC_AGENT: There is free patient parking available in the surface lot right in front of the building.  
[00:54] PATIENT_BOT: Oh, that's great. And do you take Aetna insurance?  
[00:59] CLINIC_AGENT: Yes. Pivot Point Orthopedics accepts most insurance plans, including Aetna. Would you like to schedule an appointment or have any other questions?  
[01:07] PATIENT_BOT: Is that all Aetna plans, or just some of them?  
[01:12] CLINIC_AGENT: We accept most Aetna plans, but coverage can vary depending on your specific policy. If you want to confirm your plan, I can help you update or check your insurance details. Would you like to do that now?  
[01:25] PATIENT_BOT: No, that's okay for now. I think that answers my question. Thank you so much for your help! Goodbye.  
