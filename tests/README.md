# Tests

```bash
make test       # unit + component, no network, no telephony
make test-llm   # LLM-backed persona tests, needs GOOGLE_API_KEY
```

`conftest.py` is autouse for every test. It makes SIP dialing, SIP transfer, agent dispatch and the Twilio client raise `telephony blocked in tests`, blocks all non-loopback network (only `@pytest.mark.llm` tests may resolve the Gemini API host), and sets dummy env vars so no real `.env` is read. `test_telephony_block.py` proves it.

| File | Marker | Covers |
|---|---|---|
| `test_telephony_block.py` | unit | the lockdown itself |
| `test_guardrails.py` | unit | destination check and lookalikes, env override attempts, repo scan for other destinations, banned imports, kill switch, dial lock |
| `test_ledger_config.py` | unit | ledger persistence, caps, audit log, cost estimate, config loading and defaults |
| `test_scenarios_persona.py` | unit | all 18 scenarios, schema rejections, spoken forms, prompt builder, state block, output filter, PII masking |
| `test_transcript_metrics.py` | unit | JSONL and Markdown, labels and timestamps, metrics math on known timelines, NN numbering |
| `test_components.py` | component | recorder with real ffmpeg, call controller timers and probes, end_call ordering, dropped calls, llm_node filter, dialer retries, SMS, judge, CLI, fallback adapters |
| `test_gemini.py` | unit | Gemini client pacing, 429 handling, structured output, message conversion |
| `test_calibration.py` | unit | judge calibration against the dry run's planted flaws |
| `test_checks.py` | unit | deterministic transcript checks fire on real failures and stay quiet on front-desk talk |
| `test_persona_llm.py` | llm | persona behavior against real Gemini models |
