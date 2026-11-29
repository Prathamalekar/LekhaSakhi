from fastapi import APIRouter, Depends

from ..language.speak_numbers import phrases
from ..settings import APP_VERSION, Settings
from .common import get_settings

router = APIRouter()


@router.get("/config")
def config(settings: Settings = Depends(get_settings)) -> dict:
    """Each provider as ready / key not set / not running, plus the version. Never a key."""
    return {"version": APP_VERSION, "providers": settings.providers()}


@router.get("/phrases")
def all_phrases() -> dict[str, dict[str, str]]:
    """Every fixed sentence by name: speak (Devanagari) and show (Roman)."""
    return phrases()
