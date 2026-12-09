"""LekhaSakhi never moves money. Her "haan" turns a request into a proposal; the office bearers'
fingerprints approve it; only then does the approvals executor post it to the books.

Demo khata = bachat 22,500 + earnings 4,500 - loans 19,000 = 8,000 available (computed, never stored)."""

import pytest
from fastapi.testclient import TestClient

from app.core.settings import Settings
from app.main import create_app
from tests.helpers import Bearers, member_ids, start_meeting

from .test_assistant import FakeRouter


@pytest.fixture
def make(fresh_db):
    clients = []

    def build(router=None, meeting=True):
        app = create_app(Settings(database_url=fresh_db, dev_sign_in=True, seed_on_start=True))   # demo khata: ₹8,000
        app.state.assistant_router_factory = lambda _s: router
        c = TestClient(app)
        c.__enter__()
        clients.append(c)
        c.bearers = Bearers(c)
        if meeting:
            m = start_meeting(c, c.bearers)
            ids = member_ids(c)
            c.put(f"/api/meetings/{m['id']}/attendance", json={"present_member_ids": list(ids.values())})
        return c

    yield build
    for c in clients:
        c.__exit__(None, None, None)


def ask(c, question):
    r = c.post("/api/assistant/ask", json={"question": question})
    assert r.status_code == 200, r.text
    return r.json()


def answer(c, action_id, **body):
    r = c.post(f"/api/assistant/actions/{action_id}/answer", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def anita(c):
    return next(m for m in c.get("/api/group").json()["members"] if m["name_roman"] == "Anita")


def available(c):
    return c.get("/api/group").json()["khata"]["available"]


def test_a_loan_moves_only_after_two_office_bearers_sign(make):
    c = make()
    out = ask(c, "अनिता को 200 का लोन दो सबके पैसे से")
    assert (out["tool"], out["via"]) == ("propose_loan", "rules")
    assert out["answer"]["speak"] == ("अनीता जी को समूह के पैसे से दो सौ रुपये का लोन दें? समूह के पास अभी आठ हज़ार रुपये हैं, "
                                     "लोन के बाद सात हज़ार आठ सौ रुपये बचेंगे। सही है?")
    pending = out["pending_action"]
    assert (pending["amount"], pending["fund_after"], pending["loan_after"], pending["needs"]) == (200, 7800, 200, 2)

    said = answer(c, pending["id"], text="हाँ")
    assert (said["result"], said["status"]) == ("submitted", "waiting")
    assert said["answer"]["speak"].startswith("प्रस्ताव बन गया। दो पदाधिकारी")
    assert anita(c)["loan_principal"] == 0 and available(c) == 8000       # her "haan" moved nothing

    first = c.bearers.sign(pending["id"], "president")
    assert (first["status"], first["approvals"]) == ("waiting", 1)
    assert anita(c)["loan_principal"] == 0
    done = c.bearers.sign(pending["id"], "secretary")
    assert done["status"] == "executed" and done["result"]["fund_after"] == 7800
    assert anita(c)["loan_principal"] == 200 and available(c) == 7800
    # A third signature, or haan again, does not give the loan twice.
    assert c.bearers.sign(pending["id"], "treasurer", expect=409)["error"]["code"] == "not_waiting"
    assert answer(c, pending["id"], text="हाँ")["result"] == "refused" and available(c) == 7800


def test_nahi_cancels_and_nothing_changes(make):
    c = make()
    pending = ask(c, "anita ko do sau ka loan de do")["pending_action"]
    assert pending["amount"] == 200                      # "दो सौ" is 200, the last "दो" means give
    out = answer(c, pending["id"], decision="no")
    assert out["result"] == "cancelled" and out["answer"]["speak"] == "ठीक है, कुछ नहीं बदला।"
    assert anita(c)["loan_principal"] == 0 and out["fund_balance"] == 8000


def test_unclear_reply_asks_again(make):
    c = make()
    pending = ask(c, "अनिता को 200 का लोन दो")["pending_action"]
    out = answer(c, pending["id"], text="पता नहीं क्या")
    assert out["result"] == "unclear" and out["answer"]["speak"] == "हाँ या नहीं बोलिए।"
    assert answer(c, pending["id"], text="जी हाँ")["result"] == "submitted"


def test_money_needs_an_open_meeting(make):
    c = make(meeting=False)
    out = ask(c, "अनिता को 200 का लोन दो")
    assert out["pending_action"] is None and out["answer"]["speak"].startswith("पैसे का काम बैठक में ही होता है")


def test_loan_bigger_than_the_fund_is_refused_before_asking(make):
    c = make()
    out = ask(c, "अनिता को दस हज़ार का लोन दो")
    assert out["pending_action"] is None and "आठ हज़ार" in out["answer"]["speak"]


def test_withdrawal_and_deposit(make):
    c = make()
    w = ask(c, "सुनीता की बचत से तीन सौ वापस दो")
    assert w["tool"] == "propose_withdrawal" and w["pending_action"]["savings_after"] == 2100
    answer(c, w["pending_action"]["id"], text="haan")
    # Sunita is the president: she may not sign her own withdrawal.
    assert c.bearers.sign(w["pending_action"]["id"], "president", expect=403)["error"]["code"] == "own_request"
    done = c.bearers.approve(w["pending_action"]["id"], "secretary", "treasurer")
    assert done["status"] == "executed" and done["result"]["savings_after"] == 2100 and available(c) == 7700

    d = ask(c, "रेखा की बचत में सौ रुपये जोड़ो")
    assert d["tool"] == "propose_deposit" and d["pending_action"]["needs"] == 1
    answer(c, d["pending_action"]["id"], decision="yes")
    done = c.bearers.approve(d["pending_action"]["id"], "president")
    assert done["status"] == "executed" and available(c) == 7800

    too_much = ask(c, "सुनीता की बचत से पाँच हज़ार वापस दो")
    assert too_much["pending_action"] is None and "बचत सिर्फ़ दो हज़ार एक सौ" in too_much["answer"]["speak"]


def test_the_fund_is_checked_again_when_the_last_fingerprint_arrives(make):
    c = make()
    first = ask(c, "अनिता को छह हज़ार का लोन दो")["pending_action"]
    second = ask(c, "मीना को पाँच हज़ार का लोन दो")["pending_action"]
    for p in (first, second):
        answer(c, p["id"], text="haan")
    assert c.bearers.approve(first["id"], "president", "secretary")["status"] == "executed"
    late = c.bearers.approve(second["id"], "president", "secretary")
    assert late["status"] == "failed" and "दो हज़ार" in late["status_line"]["speak"]
    assert available(c) == 2000


def test_missing_amount_is_asked_for(make):
    c = make()
    out = ask(c, "अनिता को लोन दो")
    assert out["pending_action"] is None and out["answer"]["speak"] == "कितने रुपये? रकम के साथ दोबारा बोलिए।"


def test_gemini_picks_the_action_but_the_amount_comes_from_our_parser(make):
    router = FakeRouter([("propose_loan", {"member": "Anita", "amount": 99999})])   # a model's amount is ignored
    c = make(router)
    out = ask(c, "please sanction 300 rupees credit for anita from common money")
    assert out["via"] == "gemini" and out["pending_action"]["amount"] == 300


def test_a_confirmed_payment_grows_the_khata_by_what_was_paid(make):
    c = make()
    meeting = c.get("/api/meetings").json()[0]["id"]
    tx = c.post("/api/transactions", json={"meeting_id": meeting, "member_id": member_ids(c)["Sunita"], "savings": 100, "repayment": 500}).json()
    c.post(f"/api/transactions/{tx['id']}/confirm")
    khata = c.get("/api/group").json()["khata"]
    # bachat +100, interest earned +50, loan down 450: available grows by exactly 600, counted once
    assert (khata["savings"], khata["earnings"], khata["loans_out"], khata["available"]) == (22600, 4550, 18550, 8600)
    out = ask(c, "समूह के खाते में कितने पैसे हैं")
    assert out["tool"] == "group_fund"
    assert out["answer"]["speak"] == ("समूह की कुल बचत बाईस हज़ार छह सौ रुपये और कमाई चार हज़ार पाँच सौ पचास रुपये है। "
                                     "अठारह हज़ार पाँच सौ पचास रुपये लोन में दिए हुए हैं, इसलिए अभी देने के लिए आठ हज़ार छह सौ रुपये हैं।")
