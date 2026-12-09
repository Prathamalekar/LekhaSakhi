"""LekhaSakhi assistant: rules answer common questions with no tokens; Gemini only routes the rest."""

import re

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.notes.gemini_client import DraftError
from app.core.settings import Settings
from tests.helpers import WITH_CONSENT, member_ids, start_meeting


class FakeRouter:
    model_id = "fake-gemini"

    def __init__(self, plans):
        self.plans = list(plans)
        self.calls = []

    def route(self, question, members, context_member):
        self.calls.append((question, members, context_member))
        plan = self.plans.pop(0)
        if isinstance(plan, Exception):
            raise plan
        return plan


@pytest.fixture
def make(fresh_db):
    clients = []

    def build(router=None):
        app = create_app(Settings(database_url=fresh_db, dev_sign_in=True, seed_on_start=True))
        app.state.assistant_router_factory = lambda _s: router
        c = TestClient(app)
        c.__enter__()
        clients.append(c)
        return c

    yield build
    for c in clients:
        c.__exit__(None, None, None)


def ask(client, question, **extra):
    r = client.post("/api/assistant/ask", json={"question": question, **extra})
    assert r.status_code == 200, r.text
    return r.json()


def test_balance_by_name_uses_rules_and_the_ledger(make):
    c = make()
    out = ask(c, "सुनीता का कितना जमा है?")
    assert (out["tool"], out["via"], out["args"]["kind"]) == ("member_balance", "rules", "savings")
    assert out["answer"]["speak"] == "सुनीता जी, आपकी कुल बचत दो हज़ार चार सौ रुपये है।"
    loan = ask(c, "meena ka loan kitna baaki hai")
    assert loan["answer"]["speak"] == "मीना जी, आपका बाकी लोन तीन हज़ार रुपये है।"


def test_follow_up_uses_the_member_from_the_last_answer(make):
    c = make()
    first = ask(c, "पुष्पा का हिसाब बताओ")
    assert first["args"]["kind"] == "both" and first["member_id"]
    follow = ask(c, "और उसका लोन?", context_member_id=first["member_id"])
    assert follow["tool"] == "member_balance" and "चार हज़ार" in follow["answer"]["speak"]


def test_meeting_questions(make):
    c = make()
    ids = member_ids(c)
    meeting = start_meeting(c)["id"]
    c.put(f"/api/meetings/{meeting}/attendance", json={"present_member_ids": [ids["Sunita"], ids["Rekha"], ids["Meena"]]})

    assert ask(c, "आज कितना जमा हुआ?", meeting_id=meeting)["answer"]["speak"] == "इस बैठक में अभी किसी ने जमा नहीं किया।"
    tx = c.post("/api/transactions", json={"meeting_id": meeting, "member_id": ids["Sunita"], "savings": 100, "repayment": 500}).json()
    c.post(f"/api/transactions/{tx['id']}/confirm")

    totals = ask(c, "आज कितना जमा हुआ?", meeting_id=meeting)
    assert totals["tool"] == "meeting_totals"
    assert totals["answer"]["speak"] == "इस बैठक में अब तक एक दीदी ने जमा किया। बचत सौ रुपये, किस्त पाँच सौ रुपये, कुल छह सौ रुपये।"
    unpaid = ask(c, "किसने अभी नहीं दिया?", meeting_id=meeting)
    assert unpaid["data"]["waiting"] == ["Rekha", "Meena"]
    paid = ask(c, "सुनीता ने आज क्या जमा किया", meeting_id=meeting)
    assert paid["tool"] == "member_paid_today" and "पाँच सौ" in paid["answer"]["speak"]


def test_english_only_member_is_found_from_hindi_speech(make):
    c = make()
    c.post("/api/demo/reset", json={"with_demo": False})
    c.post("/api/group", json={"name": "United Mahila"})
    c.post("/api/members", json={**WITH_CONSENT, "name_roman": "anita", "savings_total": 700})
    out = ask(c, "अनिता की बचत कितनी है")
    assert out["answer"]["speak"] == "अनिता जी, आपकी कुल बचत सात सौ रुपये है।"


def test_notes_questions(make):
    c = make()
    meeting = start_meeting(c, date="2026-11-30")["id"]
    c.post(f"/api/meetings/{meeting}/utterances", json={"kind": "discussion", "text": "अगली बैठक पाँच तारीख को पंचायत भवन में"})
    c.post(f"/api/meetings/{meeting}/notes/draft", json={})
    out = ask(c, "अगली बैठक कब है?", meeting_id=meeting)
    assert out["tool"] == "meeting_notes" and "पाँच दिसंबर" in out["answer"]["speak"]


def test_gemini_routes_only_what_rules_cannot(make):
    router = FakeRouter([("group_overview", {})])
    c = make(router)
    out = ask(c, "हमारे पूरे ग्रुप की हालत क्या है")       # no rule matches this wording
    assert (out["via"], out["model"], out["tool"]) == ("gemini", "fake-gemini", "group_overview")
    assert out["answer"]["speak"].startswith("समूह में दस सदस्य हैं।")
    assert router.calls[0][1][:2] == ["Sunita", "Rekha"]    # only names go to the model, never balances
    ask(c, "सुनीता का कितना जमा है?")                        # rules: Gemini isn't called
    assert len(router.calls) == 1


def test_unknown_tool_and_gemini_failure_and_no_key(make):
    c = make(FakeRouter([("transfer_money", {"to": "me"}), DraftError("server", "503")]))
    assert ask(c, "kuch bhi")["tool"] == "cannot_answer"
    busy = ask(c, "kuch aur")
    assert busy["via"] == "fallback" and busy["answer"]["speak"] == "अभी जवाब नहीं मिल पाया, थोड़ी देर में दोबारा पूछिए।"
    no_key = make(None)
    out = ask(no_key, "मौसम कैसा है")
    assert out["tool"] == "cannot_answer" and out["via"] == "rules"


def test_answers_are_spoken_in_devanagari_only(make):
    c = make()
    for q in ("सुनीता का हिसाब", "कमला का लोन", "समूह में कुल कितना है"):
        assert not re.search(r"[A-Za-z0-9]", ask(c, q)["answer"]["speak"]), q
