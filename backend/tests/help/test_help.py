"""help: each screen's spoken help, the lessons, and the note on what is new; all from the phrase
files, so her phone has the same lines offline."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app.core.phrases import phrases
from app.core.settings import Settings
from app.help.content import LESSONS, SCREENS, WHATS_NEW, lesson
from app.main import create_app
from app.voice.phone_fixtures import FRONTEND_LANG, PHONE_PHRASE_PREFIXES, PHONE_PHRASES


@pytest.fixture
def c(fresh_db):
    with TestClient(create_app(Settings(database_url=fresh_db, dev_sign_in=True, seed_on_start=True))) as client:
        yield client


def test_every_screen_lesson_and_note_has_its_lines():
    hindi = phrases()
    assert all(key in hindi for key in SCREENS.values())
    for topic, item in LESSONS.items():
        assert f"lesson_{topic}_title" in hindi
        assert [f"lesson_{topic}_{n}" in hindi for n in range(1, item.steps + 2)] == [True] * item.steps + [False]
    assert all(key in hindi for _, key in WHATS_NEW)
    assert [v for v, _ in WHATS_NEW] == sorted((v for v, _ in WHATS_NEW), reverse=True)


def test_the_phone_has_every_help_line_to_say_offline():
    phone = json.loads((FRONTEND_LANG / "hi" / "phrases.json").read_text(encoding="utf-8"))
    keys = [*SCREENS.values(), *(k for _, k in WHATS_NEW),
            *(f"lesson_{t}_{n}" for t, item in LESSONS.items() for n in ("title", *range(1, item.steps + 1)))]
    assert all(k.startswith(PHONE_PHRASE_PREFIXES) or k in PHONE_PHRASES for k in keys)
    assert [k for k in keys if k not in phone] == []


def test_a_lesson_says_its_example_numbers_as_words():
    _, title, steps = lesson("interest")
    assert title.show == "Byaaj kaise lagta hai"
    assert "दस हज़ार रुपये" in steps[0].speak and "सौ रुपये" in steps[0].speak and "₹10,000" in steps[0].show


def test_help_over_http(c):
    index = c.get("/api/help").json()
    assert "turn" in index["screens"] and {lesson["topic"] for lesson in index["lessons"]} == set(LESSONS)
    assert index["whats_new_version"] == WHATS_NEW[0][0]
    turn = c.get("/api/help/screens/turn")
    assert turn.status_code == 200 and "हाँ" in turn.json()["line"]["speak"]
    seal = c.get("/api/help/lessons/seal").json()
    assert seal["picture"] == "stamp" and len(seal["steps"]) == 3
    for path in ("/api/help/screens/nowhere", "/api/help/lessons/nothing"):
        r = c.get(path)
        assert (r.status_code, r.json()["error"]["code"]) == (404, "help_unknown")
    assert len(c.get("/api/help/whats-new").json()["notes"]) == len(WHATS_NEW)
    assert c.get("/api/help/whats-new", params={"since": WHATS_NEW[0][0]}).json()["notes"] == []


def test_help_follows_her_language_and_falls_back_to_hindi(c):
    r = c.get("/api/help/screens/turn", headers={"X-Language": "mr"})
    assert r.status_code == 200 and r.json()["line"]["speak"]
