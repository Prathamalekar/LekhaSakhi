"""Shared helpers for the notes tests. Gemini is replaced by a fake that returns stored replies."""

import json
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.notes.checker import Checker
from app.notes.prompt import MemberFact
from tests.helpers import start_meeting as open_meeting
from app.core.settings import Settings

MEETINGS = Path(__file__).parent / "fixtures" / "meetings"


def golden(name: str) -> dict:
    return json.loads((MEETINGS / f"{name}.json").read_text(encoding="utf-8"))


class FakeModel:
    """Stands in for GeminiClient: returns stored replies (or raises stored errors), in order."""

    model_id = "fake-gemini"

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls: list[str] = []

    def draft(self, system_instruction: str, contents: str) -> str:
        self.calls.append(contents)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply if isinstance(reply, str) else json.dumps(reply, ensure_ascii=False)


MEMBERS = [
    MemberFact("m-sunita", "Sunita", "सुनीता", ["सुनिता", "sunita"], True),
    MemberFact("m-rekha", "Rekha", "रेखा", ["rekha"], True),
    MemberFact("m-meena", "Meena", "मीना", ["मिना", "meena"], True),
]


def make_checker(lines: list[str], meeting_date: date = date(2026, 11, 30)) -> Checker:
    return Checker(MEMBERS, meeting_date, {f"u{i + 1}": t for i, t in enumerate(lines)})


@pytest.fixture
def app_with(fresh_db):
    """A demo-group app whose notes model is the given fake (or no model at all)."""
    clients = []

    def build(fake: FakeModel | None, **settings):
        app = create_app(Settings(database_url=fresh_db, dev_sign_in=True, seed_on_start=True, **settings))
        app.state.notes_model_factory = lambda _settings: fake
        app.state.notes_sleep = lambda _seconds: None
        client = TestClient(app)
        client.__enter__()
        clients.append(client)
        return client

    yield build
    for c in clients:
        c.__exit__(None, None, None)


def start_meeting(client, utterances: list[str], meeting_date: str = "2026-11-30") -> int:
    meeting = open_meeting(client, date=meeting_date)
    for text in utterances:
        r = client.post(f"/api/meetings/{meeting['id']}/utterances", json={"kind": "discussion", "text": text})
        assert r.status_code == 200, r.text
    return meeting["id"]
