# Clinic Agent Voice Tester
# Usage: make call SCENARIO=all | make dryrun SCENARIO=book_routine | make analyze CALL=3

SCENARIO ?= all
CALL ?= all
DAYS ?= 14
UV ?= uv
PY := $(UV) run python -m caller

.PHONY: help setup check-ffmpeg lint format typecheck call worker dryrun analyze calibrate ledger list purge test test-llm

help:
	@echo "setup    install deps, pre-commit hooks, check ffmpeg"
	@echo "lint     ruff check and format check"
	@echo "call     place calls: make call SCENARIO=all"
	@echo "worker   run the LiveKit worker on its own (two-process mode)"
	@echo "dryrun   text-only dry run: make dryrun SCENARIO=all"
	@echo "analyze  judge calls and draft the bug report: make analyze CALL=all"
	@echo "calibrate judge the dry-run transcripts against the planted flaws (after make dryrun)"
	@echo "ledger   show calls and estimated spend"
	@echo "list     list scenarios"
	@echo "purge    delete per-call run folders older than DAYS (default 14)"
	@echo "test     unit + component tests (no network)"
	@echo "test-llm LLM-backed persona tests (Gemini free tier)"

setup:
	$(UV) sync
	$(UV) run pre-commit install
	@$(MAKE) --no-print-directory check-ffmpeg

check-ffmpeg:
	@command -v ffmpeg >/dev/null 2>&1 && echo "ffmpeg: ok" || \
		(echo "ffmpeg not found. Install it before placing calls (see README)." && exit 1)

lint:
	$(UV) run ruff check src
	$(UV) run ruff format --check src

format:
	$(UV) run ruff check --fix src
	$(UV) run ruff format src

call:
	$(PY) run --scenario $(SCENARIO)

worker:
	$(PY) worker start

dryrun:
	$(PY) dryrun --scenario $(SCENARIO)

analyze:
	$(PY) analyze --call $(CALL)

# Judge the dry-run transcripts against the fake clinic's planted flaws.
calibrate:
	$(PY) calibrate

ledger:
	$(PY) ledger

list:
	$(PY) list

purge:
	$(PY) purge --days $(DAYS)

# Unit and component tests only. Telephony and network are blocked in tests/conftest.py.
test:
	$(UV) run pytest -q -m "unit or component"

# Real Gemini calls, paced 12 s apart. Needs GOOGLE_API_KEY in the environment.
test-llm:
	$(UV) run pytest -q -m llm
