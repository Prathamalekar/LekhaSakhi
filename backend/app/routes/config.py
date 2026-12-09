from fastapi import APIRouter, Depends

from ..core.phrases import phrases
from ..notes.gemini_client import runtime_status
from ..core.settings import APP_VERSION, Settings
from ..schemas import ConfigOut
from .common import get_settings

router = APIRouter()


@router.get("/config", response_model=ConfigOut, response_model_exclude_unset=True)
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
