"""help over HTTP: the screens and lessons there are, one screen's help, one lesson, and what is new
since the version her phone last played. Nothing of a group's: any signed-in person may ask."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from ..help.content import LESSONS, SCREENS, help_here, latest_version, lesson, whats_new
from ..schemas import PhraseOut
from .common import phrase

router = APIRouter()


class LessonCardOut(BaseModel):
    topic: str
    picture: str
    title: PhraseOut


class HelpIndexOut(BaseModel):
    screens: list[str]
    lessons: list[LessonCardOut]
    whats_new_version: str


class HelpOut(BaseModel):
    screen: str
    line: PhraseOut


class LessonOut(BaseModel):
    topic: str
    picture: str
    title: PhraseOut
    steps: list[PhraseOut]


class NoteOut(BaseModel):
    version: str
    line: PhraseOut


class WhatsNewOut(BaseModel):
    version: str
    notes: list[NoteOut]


@router.get("/help", response_model=HelpIndexOut)
def index() -> HelpIndexOut:
    return HelpIndexOut(screens=sorted(SCREENS),
                        lessons=[LessonCardOut(topic=t, picture=item.picture, title=phrase(lesson(t)[1]))
                                 for t, item in LESSONS.items()],
                        whats_new_version=latest_version())


@router.get("/help/screens/{screen}", response_model=HelpOut)
def screen(screen: str) -> HelpOut:
    """`help_here`: what "madad" says on this screen."""
    return HelpOut(screen=screen, line=phrase(help_here(screen)))


@router.get("/help/lessons/{topic}", response_model=LessonOut)
def one_lesson(topic: str) -> LessonOut:
    """`lesson`: a short spoken lesson, step by step, with its picture."""
    found, title, steps = lesson(topic)
    return LessonOut(topic=topic, picture=found.picture, title=phrase(title), steps=[phrase(s) for s in steps])


@router.get("/help/whats-new", response_model=WhatsNewOut)
def whats_new_since(since: str | None = None) -> WhatsNewOut:
    """The notes after `since` (the version her phone last played), to play once."""
    return WhatsNewOut(version=latest_version(),
                       notes=[NoteOut(version=v, line=phrase(line)) for v, line in whats_new(since)])
