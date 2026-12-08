"""Server-side listening and speaking. Off by default: the browser does both.

The provider adapters (Sarvam, Vosk) are not built yet, so these endpoints
report why they can't run instead of failing with an error page.
"""

from fastapi import APIRouter, Depends, File, Form, UploadFile

from ..core.errors import ApiError
from ..schemas import TtsIn
from ..core.settings import READY, Settings
from .common import get_settings

router = APIRouter()


def _unavailable(settings: Settings, provider: str) -> ApiError:
    status = settings.status(provider)
    if status != READY:
        code = status.replace(" ", "_")  # key_not_set | not_running
        return ApiError(503, code, f"{provider}: {status}. The browser is used instead.")
    return ApiError(501, "not_available", f"The {provider} adapter is not built yet. The browser is used instead.")


@router.post("/stt")
def speech_to_text(provider: str = Form("sarvam"), audio: UploadFile | None = File(None),
                   settings: Settings = Depends(get_settings)) -> dict:
    raise _unavailable(settings, provider)


@router.post("/tts")
def text_to_speech(body: TtsIn, settings: Settings = Depends(get_settings)) -> dict:
    raise _unavailable(settings, body.provider)
