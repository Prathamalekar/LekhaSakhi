from fastapi import APIRouter, Depends

from ..language.speak_numbers import phrases
from ..notes.gemini_client import runtime_status
from ..settings import APP_VERSION, Settings
from .common import get_settings

router = APIRouter()


@router.get("/config")
def config(settings: Settings = Depends(get_settings)) -> dict:
    """Each provider as ready / key not set / not running, plus the version. Never a key."""
    providers = settings.providers()
    learned = runtime_status()          # e.g. "key rejected", learned on the last Gemini call
    if learned and settings.gemini_api_key:
        providers["notes"]["options"]["gemini"] = learned
    return {"version": APP_VERSION, "providers": providers}


@router.get("/phrases")
def all_phrases() -> dict[str, dict[str, str]]:
    """Every fixed sentence by name: speak (Devanagari) and show (Roman)."""
    return phrases()
