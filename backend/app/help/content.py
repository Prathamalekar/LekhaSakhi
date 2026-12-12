"""What the help says: each screen's help line, the lessons with their pictures and example
numbers, and the notes on each update, newest first. The words are in the phrase files."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..core.errors import api_error
from ..core.phrases import Line, say

# Each screen of the app (her own phone, the group phone, the console) and its help line.
SCREENS: dict[str, str] = {
    "khata": "me_help_khata", "loan": "me_help_loan", "approvals": "me_help_approvals", "privacy": "me_help_privacy",
    "goals": "me_help_goals", "schemes": "me_help_schemes", "income": "me_help_income",
    "settings": "me_help_settings", "federation": "me_help_federation",
    "meeting_home": "help_meeting_home", "quorum": "help_quorum", "attendance": "help_attendance",
    "turn": "help_turn", "requests": "help_requests", "group_money": "help_group_money",
    "cash_count": "help_cash_count", "seal": "help_seal", "notes": "help_notes",
    "ledger": "help_ledger", "members": "help_members",
}


@dataclass(frozen=True)
class Lesson:
    topic: str
    picture: str                        # an icon name the phone draws (lucide)
    steps: int
    values: dict[str, Any] = field(default_factory=dict)   # example numbers, said as words in her language


LESSONS: dict[str, Lesson] = {lesson.topic: lesson for lesson in (
    Lesson("haan", "circle-check", 3),
    Lesson("interest", "percent", 3, {"loan": 10000, "interest": 100}),
    Lesson("approval", "fingerprint", 3),
    Lesson("qr", "qr-code", 3),
    Lesson("seal", "stamp", 3),
    Lesson("books_check", "shield-check", 3),
)}

# (version, phrase key), newest first. A version is the day it shipped, and a number if two ship that day.
WHATS_NEW: list[tuple[str, str]] = [
    ("2026-12-12", "whats_new_2026_12_12"),
]


def help_here(screen: str) -> Line:
    """`help_here`: the spoken help for one screen, in her language."""
    key = SCREENS.get(screen)
    if key is None:
        raise api_error("help_unknown", "help_unknown", 404)
    return say(key)


def lesson(topic: str) -> tuple[Lesson, Line, list[Line]]:
    """`lesson`: a lesson's title and its steps, in her language, with its example numbers in words."""
    found = LESSONS.get(topic)
    if found is None:
        raise api_error("help_unknown", "help_unknown", 404)
    steps = [say(f"lesson_{topic}_{n}", **found.values) for n in range(1, found.steps + 1)]
    return found, say(f"lesson_{topic}_title"), steps


def whats_new(since: str | None) -> list[tuple[str, Line]]:
    """The notes newer than the version her phone last played (all of them when it played none)."""
    return [(version, say(key)) for version, key in WHATS_NEW if since is None or version > since]


def latest_version() -> str:
    return WHATS_NEW[0][0]
