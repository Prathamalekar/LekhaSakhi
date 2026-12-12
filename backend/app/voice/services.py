"""Which voice services are switched on, from the settings. Routes take these as dependencies,
so tests swap in fakes and a missing key simply means an empty chain ("key not set")."""

from __future__ import annotations

from ..core.settings import READY, Settings
from .providers.sarvam import Sarvam
from .providers.server import SpeechServer
from .providers.wispr import Wispr


def listeners_for(settings: Settings) -> list:
    """Our own server first, then Sarvam."""
    out: list = []
    if settings.status("server") == READY:
        out.append(SpeechServer(settings.speech_server_url, settings.voice_timeout_seconds))
    if settings.status("sarvam") == READY:
        out.append(Sarvam(settings.sarvam_api_key, settings.voice_timeout_seconds))
    return out


def speaker_for(settings: Settings):
    return Sarvam(settings.sarvam_api_key, settings.voice_timeout_seconds) if settings.status("sarvam") == READY else None


def dictators_for(settings: Settings) -> list:
    """Wispr Flow first (16 kHz WAV), then Sarvam."""
    out: list = []
    if settings.status("wispr") == READY:
        out.append(Wispr(settings.wispr_api_key, max(30, settings.voice_timeout_seconds)))
    if settings.status("sarvam") == READY:
        out.append(Sarvam(settings.sarvam_api_key, settings.voice_timeout_seconds))
    return out


def extractor_for(settings: Settings):
    """Gemini for messy sentences, only when LLM_PROVIDER=gemini and the key is set."""
    if not settings.llm_ready:
        return None
    from .providers.gemini import GeminiExtractor
    return GeminiExtractor(settings.gemini_api_key, settings.gemini_model, settings.voice_timeout_seconds,
                           settings.gemini_fallback_model)


def router_for(settings: Settings):
    """Gemini picks the screen her sentence asks for, whenever its key is set: it never sees money."""
    if settings.status("gemini") != READY:
        return None
    from .providers.gemini import GeminiExtractor
    return GeminiExtractor(settings.gemini_api_key, settings.gemini_model, settings.voice_timeout_seconds,
                           settings.gemini_fallback_model)
