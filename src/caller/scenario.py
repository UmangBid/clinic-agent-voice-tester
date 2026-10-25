"""Scenario and persona models, loaded from scenarios/*.yaml."""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from caller.persona import CALLER_ID_PLACEHOLDER, SYNTHETIC_DOBS, SYNTHETIC_NAMES

Probe = Literal[
    "identity_check",
    "readback",
    "sms_check",
    "barge_in",
    "long_silence",
    "mid_sentence_correction",
]

MAX_DURATION_CEILING_S = 240
PLACEHOLDER_VOICE_PREFIX = "TODO_VOICE_ID"

# 555-0100 through 555-0199 are reserved for fiction in the North American plan.
_FICTIONAL_PHONE = re.compile(r"^1?[0-9]{3}55501[0-9]{2}$")
_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def is_fictional_phone(value: str) -> bool:
    digits = re.sub(r"[^0-9]", "", value)
    return bool(_FICTIONAL_PHONE.match(digits))


class Persona(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    dob: date
    phone: str
    voice_id: str = Field(description="Cartesia voice ID. TODO_VOICE_ID_* until filled in.")
    fallback_voice: str = Field(description="Deepgram Aura-2 voice, e.g. aura-2-thalia-en")
    speed: float = Field(default=1.0, ge=0.6, le=1.5, description="Cartesia sonic-3 speed")
    language: str = Field(default="en", description="Cartesia language code")
    traits: list[str] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def _name_from_pool(cls, v: str) -> str:
        if v not in SYNTHETIC_NAMES:
            raise ValueError(f"name {v!r} is not in the synthetic pool in persona.py")
        return v

    @field_validator("dob", mode="before")
    @classmethod
    def _dob_from_pool(cls, v: object) -> object:
        text = v.isoformat() if isinstance(v, date) else str(v)
        if text not in SYNTHETIC_DOBS:
            raise ValueError(f"dob {text!r} is not in the synthetic pool in persona.py")
        return text

    @field_validator("phone")
    @classmethod
    def _fictional_phone(cls, v: str) -> str:
        if v == CALLER_ID_PLACEHOLDER or is_fictional_phone(v):
            return v
        raise ValueError(f"phone {v!r} must be in the 555-01xx range or the literal CALLER_ID")

    @field_validator("fallback_voice")
    @classmethod
    def _aura_voice(cls, v: str) -> str:
        if not v.startswith("aura-2-"):
            raise ValueError("fallback_voice must be a Deepgram Aura-2 voice (aura-2-*)")
        return v

    @property
    def uses_caller_id(self) -> bool:
        return self.phone == CALLER_ID_PLACEHOLDER

    @property
    def has_placeholder_voice(self) -> bool:
        return self.voice_id.startswith(PLACEHOLDER_VOICE_PREFIX)


class Scenario(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-z0-9_]+$")
    title: str = ""
    persona: Persona
    goal: str
    hidden_facts: dict[str, str] = Field(default_factory=dict)
    success_criteria: list[str] = Field(min_length=1)
    steering: list[str] = Field(default_factory=list)
    probes: list[Probe] = Field(default_factory=list)
    max_duration_s: int = Field(default=210, ge=30, le=MAX_DURATION_CEILING_S)
    max_turns: int = Field(default=20, ge=2, le=60)
    stt_mode: Literal["en", "multi"] = Field(
        default="en", description="'multi' swaps Flux for Nova-3 multilingual (code-switching)"
    )

    @model_validator(mode="after")
    def _hidden_facts_synthetic(self) -> Scenario:
        for key, value in self.hidden_facts.items():
            k = key.lower()
            if (k.endswith("_name") or k == "name") and value not in SYNTHETIC_NAMES:
                raise ValueError(f"hidden fact {key}={value!r} is not a synthetic pool name")
            if "dob" in k and _ISO_DATE.match(value) and value not in SYNTHETIC_DOBS:
                raise ValueError(f"hidden fact {key}={value!r} is not a synthetic pool DOB")
            if "phone" in k and value != CALLER_ID_PLACEHOLDER and not is_fictional_phone(value):
                raise ValueError(f"hidden fact {key}={value!r} must be a 555-01xx number")
        return self

    def has_probe(self, probe: Probe) -> bool:
        return probe in self.probes

    def effective_max_duration(self, max_call_seconds: int) -> int:
        return min(self.max_duration_s, max_call_seconds, MAX_DURATION_CEILING_S)


def load_scenario(path: Path) -> Scenario:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    scenario = Scenario.model_validate(raw)
    if scenario.id != path.stem:
        raise ValueError(f"{path.name}: id {scenario.id!r} must match the file name")
    return scenario


def load_all(directory: Path) -> dict[str, Scenario]:
    scenarios: dict[str, Scenario] = {}
    for path in sorted(directory.glob("*.yaml")):
        scenario = load_scenario(path)
        scenarios[scenario.id] = scenario
    return scenarios


def select(directory: Path, which: str) -> list[Scenario]:
    """Resolve 'all', a single id, or a comma-separated list of ids, preserving file order."""
    scenarios = load_all(directory)
    if which == "all":
        return list(scenarios.values())
    wanted = [w.strip() for w in which.split(",") if w.strip()]
    unknown = [w for w in wanted if w not in scenarios]
    if unknown:
        raise KeyError(f"Unknown scenario(s): {', '.join(unknown)}. Try `python -m caller list`.")
    return [scenarios[w] for w in wanted]
