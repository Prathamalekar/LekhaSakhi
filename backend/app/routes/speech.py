"""The voice routes: listen (/stt), speak (/tts), dictate notes, and the language packs.

The browser still listens and speaks by itself when no server service is set up; these answer
"key not set" then, with a line the app can say. Audio is never stored.
"""

from __future__ import annotations

import base64

from fastapi import APIRouter, Depends, File, Form, UploadFile
from pydantic import BaseModel, Field
from sqlmodel import Session

from ..core.errors import fail
from ..core.phrases import phrases
from ..core.settings import Settings
from ..identity import Person, current_person
from ..schemas import DictateOut, HeardOut, LanguageOut, SpokenOut, TtsIn
from ..voice import services
from ..voice.dictate import MAX_DICTATION_BYTES, dictate
from ..voice.language_pack import available_languages, language_pack
from ..voice.listen import MAX_AUDIO_BYTES, listen
from ..voice.route import MAX_TEXT, route_intent
from ..voice.providers.base import Audio
from ..voice.speak import speak
from .common import get_session, get_settings, require_open, the_meeting, the_member
from .utterances import add_utterance, utterance_out

router = APIRouter()


class RouteIn(BaseModel):
    text: str = Field(max_length=MAX_TEXT)
    places: list[str] = Field(max_length=20)


class RouteOut(BaseModel):
    place: str | None          # None: the server could not tell; the phone decides by itself
    source: str                # gemini | not_set


def get_router(settings: Settings = Depends(get_settings)):
    return services.router_for(settings)


def get_listeners(settings: Settings = Depends(get_settings)) -> list:
    return services.listeners_for(settings)


def get_speaker(settings: Settings = Depends(get_settings)):
    return services.speaker_for(settings)


def get_dictators(settings: Settings = Depends(get_settings)) -> list:
    return services.dictators_for(settings)


async def _read(audio: UploadFile | None, limit: int) -> Audio:
    if audio is None:
        return Audio(b"")                     # listen/dictate refuse it after checking the service is set up
    data = await audio.read(limit + 1)        # never more than the limit in memory
    return Audio(data, audio.filename or "audio", audio.content_type or "application/octet-stream")


@router.post("/voice/route", response_model=RouteOut)
def route(body: RouteIn, model=Depends(get_router)) -> RouteOut:
    """`route_intent`: the screen her sentence asks for. Never an amount; the screen asks again."""
    if model is None:
        return RouteOut(place=None, source="not_set")
    return RouteOut(place=route_intent(body.text, body.places, extractor=model), source=model.name)


@router.get("/voice/languages", response_model=list[LanguageOut])
def languages(person: Person = Depends(current_person)) -> list[LanguageOut]:
    out = []
    for code in available_languages():
        pack = language_pack(code)
        out.append(LanguageOut(code=pack.code, name=pack.name, name_roman=pack.name_roman, script=pack.script,
                               speech_code=pack.speech_code, voices=sorted(pack.voices), default_voice=pack.default_voice))
    return out


@router.post("/stt", response_model=HeardOut)
async def speech_to_text(audio: UploadFile | None = File(None), language: str = Form("hi"),
                         expect: str = Form("amounts"), listeners: list = Depends(get_listeners),
                         person: Person = Depends(current_person)) -> HeardOut:
    """`listen`: the alternatives go to /api/understand next, exactly as the browser's would."""
    heard = listen(await _read(audio, MAX_AUDIO_BYTES), language, expect, listeners=listeners)
    return HeardOut(alternatives=[{"text": a.text, "confidence": a.confidence} for a in heard.alternatives],
                    provider=heard.provider, language=heard.language)


@router.post("/tts", response_model=SpokenOut)
def text_to_speech(body: TtsIn, speaker=Depends(get_speaker), person: Person = Depends(current_person)) -> SpokenOut:
    """`speak`: a fixed phrase by its key (cached), or a line of text (not cached)."""
    language_pack(body.language)
    if body.phrase_key:
        template = phrases(body.language).get(body.phrase_key)
        if template is None or "{" in template["speak"]:
            fail("phrase_not_fixed", "voice_unknown", 422)
        text, fixed = template["speak"], True
    else:
        text, fixed = body.text, False
    spoken = speak(text, body.language, body.voice, speaker=speaker, fixed=fixed, pace=body.pace)
    return SpokenOut(audio_base64=base64.b64encode(spoken.audio).decode("ascii"), mime=spoken.mime,
                     provider=spoken.provider, voice=spoken.voice, cached=spoken.cached)


@router.post("/meetings/{meeting_id}/dictate", response_model=DictateOut)
async def dictate_note(meeting_id: str, audio: UploadFile | None = File(None), language: str = Form("hi"),
                       member_id: str | None = Form(None), dictators: list = Depends(get_dictators),
                       session: Session = Depends(get_session)) -> DictateOut:
    """`dictate`: free speech into the meeting transcript as discussion. Never read for amounts."""
    meeting = the_meeting(session, meeting_id)
    require_open(meeting)
    if member_id is not None:
        the_member(session, member_id)
    said = dictate(await _read(audio, MAX_DICTATION_BYTES), language, dictators=dictators)
    if not said.text:
        fail("audio_empty", "voice_audio_empty", 422)
    row = add_utterance(session, meeting_id, "discussion", said.text, member_id, [], None, said.provider)
    session.commit()
    return DictateOut(utterance=utterance_out(row), provider=said.provider)
