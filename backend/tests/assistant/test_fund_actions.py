"""LekhaSakhi moves money only after "haan": loans from the khata, withdrawals, deposits.

Demo khata = bachat 22,500 + earnings 4,500 - loans 19,000 = 8,000 available (computed, never stored)."""

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import Settings

from .test_assistant import FakeRouter


@pytest.fixture
def make(tmp_path):
    clients = []

    def build(router=None):
        app = create_app(Settings(data_dir=str(tmp_path), seed_on_start=True))   # demo khata: ₹8,000
        app.state.assistant_router_factory = lambda _s: router
        c = TestClient(app)
        c.__enter__()
        clients.append(c)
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


def test_loan_from_the_group_fund_waits_for_haan(make):
    c = make()
    out = ask(c, "अनिता को 200 का लोन दो सबके पैसे से")
    assert (out["tool"], out["via"]) == ("propose_loan", "rules")
    assert out["answer"]["speak"] == ("अनीता जी को समूह के पैसे से दो सौ रुपये का लोन दें? समूह के पास अभी आठ हज़ार रुपये हैं, "
                                     "लोन के बाद सात हज़ार आठ सौ रुपये बचेंगे। सही है?")
    pending = out["pending_action"]
    assert (pending["amount"], pending["fund_after"], pending["loan_after"]) == (200, 7800, 200)
    # Nothing has moved yet.
    assert anita(c)["loan_principal"] == 0 and c.get("/api/group").json()["khata"]["available"] == 8000

    done = answer(c, pending["id"], text="हाँ")
    assert done["result"] == "confirmed" and (done["loan_principal"], done["fund_balance"]) == (200, 7800)
    khata = c.get("/api/group").json()["khata"]
    assert (khata["loans_out"], khata["available"]) == (19200, 7800)      # the khata follows her loan
    assert done["answer"]["speak"].startswith("अनीता जी को दो सौ रुपये का लोन दे दिया गया।")
    assert anita(c)["loan_principal"] == 200
    # Saying haan again doesn't give the loan twice.
    again = answer(c, pending["id"], text="हाँ")
    assert again["result"] == "refused" and again["fund_balance"] == 7800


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
    assert answer(c, pending["id"], text="जी हाँ")["result"] == "confirmed"


def test_loan_bigger_than_the_fund_is_refused_before_asking(make):
    c = make()
    out = ask(c, "अनिता को दस हज़ार का लोन दो")
    assert out["pending_action"] is None and "आठ हज़ार" in out["answer"]["speak"]


def test_withdrawal_and_deposit(make):
    c = make()
    w = ask(c, "सुनीता की बचत से तीन सौ वापस दो")
    assert w["tool"] == "propose_withdrawal" and w["pending_action"]["savings_after"] == 2100
    done = answer(c, w["pending_action"]["id"], text="haan")
    assert (done["savings_total"], done["fund_balance"]) == (2100, 7700)

    d = ask(c, "रेखा की बचत में सौ रुपये जोड़ो")
    assert d["tool"] == "propose_deposit"
    done = answer(c, d["pending_action"]["id"], decision="yes")
    assert (done["savings_total"], done["fund_balance"]) == (2500, 7800)

    too_much = ask(c, "सुनीता की बचत से पाँच हज़ार वापस दो")
    assert too_much["pending_action"] is None and "बचत सिर्फ़ दो हज़ार एक सौ" in too_much["answer"]["speak"]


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
    meeting = c.post("/api/meetings", json={}).json()["id"]
    tx = c.post("/api/transactions", json={"meeting_id": meeting, "member_id": 1, "savings": 100, "repayment": 500}).json()
    c.post(f"/api/transactions/{tx['id']}/confirm")
    khata = c.get("/api/group").json()["khata"]
    # bachat +100, interest earned +50, loan down 450: available grows by exactly 600, counted once
    assert (khata["savings"], khata["earnings"], khata["loans_out"], khata["available"]) == (22600, 4550, 18550, 8600)
    out = ask(c, "समूह के खाते में कितने पैसे हैं")
    assert out["tool"] == "group_fund"
    assert out["answer"]["speak"] == ("समूह की कुल बचत बाईस हज़ार छह सौ रुपये और कमाई चार हज़ार पाँच सौ पचास रुपये है। "
                                     "अठारह हज़ार पाँच सौ पचास रुपये लोन में दिए हुए हैं, इसलिए अभी देने के लिए आठ हज़ार छह सौ रुपये हैं।")


def test_old_databases_get_the_new_column(tmp_path):
    import sqlite3
    db = tmp_path / "bolti.db"
    con = sqlite3.connect(db)
    con.execute('CREATE TABLE "group" (id INTEGER PRIMARY KEY, name TEXT, savings_per_meeting INTEGER, '
                'interest_rate_percent_per_month INTEGER, meeting_frequency TEXT)')
    con.execute('INSERT INTO "group" VALUES (1, \'Old SHG\', 100, 1, \'monthly\')')
    con.commit()
    con.close()
    with TestClient(create_app(Settings(data_dir=str(tmp_path)))) as c:
        g = c.get("/api/group").json()
    assert (g["name"], g["opening_earnings"], g["khata"]["available"]) == ("Old SHG", 0, 0)
