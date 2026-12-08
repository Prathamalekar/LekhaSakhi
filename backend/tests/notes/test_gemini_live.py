"""Real Gemini call on the golden meeting. Runs only when GEMINI_API_KEY is set (never in CI).

If Google says every model is overloaded (503 "high demand"), the test is skipped, not failed:
that is Google's side, and the app itself falls back to template notes in that case.
"""

import os
import time
from datetime import date

import pytest

from app.notes.gemini_client import DraftError, GeminiClient
from app.notes.prompt import SYSTEM_INSTRUCTION, Line, build_request
from app.notes.schema import NotesDraft
from app.core.settings import DEFAULT_GEMINI_FALLBACK, DEFAULT_GEMINI_MODEL

from .conftest import MEMBERS, golden, make_checker

pytestmark = pytest.mark.skipif(not os.getenv("GEMINI_API_KEY"), reason="GEMINI_API_KEY not set")


def test_golden_meeting_with_real_gemini():
    g = golden("goat_loan")
    lines = [Line(f"u{i + 1}", "discussion", None, t) for i, t in enumerate(g["utterances"])]
    client = GeminiClient(os.environ["GEMINI_API_KEY"], os.getenv("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL, 60,
                          os.getenv("GEMINI_FALLBACK_MODEL") or DEFAULT_GEMINI_FALLBACK)
    request = build_request("Jai Maa Durga SHG", g["date"], MEMBERS, lines)

    raw = None
    for attempt, wait in enumerate((0, 5, 15)):
        time.sleep(wait)
        try:
            raw = client.draft(SYSTEM_INSTRUCTION, request)
            break
        except DraftError as exc:
            if exc.kind not in ("server", "rate_limit"):
                raise                               # a real problem: bad key, blocked, invalid
            print(f"attempt {attempt + 1}: {exc}")
    if raw is None:
        pytest.skip("Gemini is overloaded right now (503/429 on every model). Try again in a few minutes.")

    print(f"drafted by: {client.model_id}")
    r = make_checker(g["utterances"], date.fromisoformat(g["date"])).check(NotesDraft.model_validate_json(raw))
    lr = r.loan_requests[0]
    assert (lr.member_name, lr.amount_requested) == ("Meena", 2000)
    assert "u1" in lr.source_ids
    assert r.next_meeting is not None and r.next_meeting.date == "2026-12-05"
    assert any("u4" in i.source_ids for i in r.issues)
    assert any(a.who == "Rekha" for a in r.action_items)
