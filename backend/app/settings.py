"""Reads environment variables once and works out which providers are usable.

Every variable is optional. A provider chosen without its key falls back to
the browser and reports "key not set". Keys are never logged or returned:
the key fields are excluded from repr() and /api/config only reports status.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

APP_VERSION = "0.1.0"
READY, KEY_NOT_SET, NOT_RUNNING = "ready", "key not set", "not running"
DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"
DEFAULT_GEMINI_FALLBACK = "gemini-3.5-flash-lite"


def _flag(value: str | None, default: bool) -> bool:
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


def _env(name: str, default: str) -> str:
    value = os.getenv(name, "")
    return value.strip() or default


def _int(name: str, default: int, low: int, high: int) -> int:
    try:
        return min(high, max(low, int(_env(name, str(default)))))
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    data_dir: str = ""                      # empty: db.py picks backend/data locally, /data in Docker
    tz: str = "Asia/Kolkata"
    seed_on_start: bool = False             # the app starts empty; the demo group is one tap away
    stt_provider: str = "browser"
    tts_provider: str = "browser"
    sarvam_api_key: str = field(default="", repr=False)
    llm_provider: str = "none"
    anthropic_api_key: str = field(default="", repr=False)
    vosk_url: str = ""
    log_level: str = "info"
    gemini_api_key: str = field(default="", repr=False)
    gemini_model: str = DEFAULT_GEMINI_MODEL
    gemini_fallback_model: str = DEFAULT_GEMINI_FALLBACK   # "none" turns it off
    notes_timeout_seconds: int = 30
    notes_max_utterances: int = 2000

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            data_dir=_env("DATA_DIR", ""),
            tz=_env("TZ", "Asia/Kolkata"),
            seed_on_start=_flag(os.getenv("SEED_ON_START"), False),
            stt_provider=_env("STT_PROVIDER", "browser").lower(),
            tts_provider=_env("TTS_PROVIDER", "browser").lower(),
            sarvam_api_key=_env("SARVAM_API_KEY", ""),
            llm_provider=_env("LLM_PROVIDER", "none").lower(),
            anthropic_api_key=_env("ANTHROPIC_API_KEY", ""),
            vosk_url=_env("VOSK_URL", ""),
            log_level=_env("LOG_LEVEL", "info").lower(),
            gemini_api_key=_env("GEMINI_API_KEY", ""),
            gemini_model=_env("GEMINI_MODEL", DEFAULT_GEMINI_MODEL),
            gemini_fallback_model=_env("GEMINI_FALLBACK_MODEL", DEFAULT_GEMINI_FALLBACK),
            notes_timeout_seconds=_int("NOTES_TIMEOUT_SECONDS", 30, 5, 120),
            notes_max_utterances=_int("NOTES_MAX_UTTERANCES", 2000, 10, 10000),
        )

    def status(self, provider: str) -> str:
        if provider == "browser":
            return READY
        if provider == "sarvam":
            return READY if self.sarvam_api_key else KEY_NOT_SET
        if provider == "vosk":
            return READY if self.vosk_url else NOT_RUNNING
        if provider == "anthropic":
            return READY if self.anthropic_api_key else KEY_NOT_SET
        if provider == "gemini":
            return READY if self.gemini_api_key else KEY_NOT_SET
        return NOT_RUNNING

    def _active(self, chosen: str, options: tuple[str, ...]) -> str:
        return chosen if chosen in options and self.status(chosen) == READY else "browser"

    def providers(self) -> dict:
        stt_options, tts_options = ("browser", "sarvam", "vosk"), ("browser", "sarvam")
        llm_ready = self.llm_provider == "anthropic" and self.status("anthropic") == READY
        return {
            "stt": {"chosen": self.stt_provider, "active": self._active(self.stt_provider, stt_options),
                    "options": {p: self.status(p) for p in stt_options}},
            "tts": {"chosen": self.tts_provider, "active": self._active(self.tts_provider, tts_options),
                    "options": {p: self.status(p) for p in tts_options}},
            "llm_helper": {"chosen": self.llm_provider, "active": "anthropic" if llm_ready else "none",
                           "options": {"anthropic": self.status("anthropic")}},
            "notes": {"chosen": "gemini" if self.gemini_api_key else "template",
                      "active": "gemini" if self.gemini_api_key else "template",
                      "model": self.gemini_model,
                      "fallback_model": self.gemini_fallback_model,
                      "options": {"gemini": self.status("gemini"), "template": READY}},
        }
