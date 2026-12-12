"""A voice note's audio, for Twilio: the one route an outside service fetches without signing in.

The address carries a one-off token (notify.service.send_voice_note); only its hash is kept, and it
works for two days. The audio is spoken from the books when fetched and never stored. Not in the
contract: no screen calls it.
"""

from __future__ import annotations

from collections.abc import Iterator

from fastapi import APIRouter, Depends, Request, Response
from sqlmodel import Session

from ..core.database import SYSTEM, scoped_session
from ..notify.service import voice_note_audio
from .speech import get_speaker

router = APIRouter()


def system_session(request: Request) -> Iterator[Session]:
    with scoped_session(request.app.state.engine, SYSTEM) as session:
        yield session


@router.get("/notify/voice/{token}.mp3", include_in_schema=False)
def voice_note(token: str, session: Session = Depends(system_session), speaker=Depends(get_speaker)) -> Response:
    spoken = voice_note_audio(session, token, speaker)
    return Response(spoken.audio, media_type=spoken.mime, headers={"Cache-Control": "no-store"})
