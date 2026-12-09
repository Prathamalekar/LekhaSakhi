""""Hisaab jaanchiye": after a sealed meeting with an approved loan, any change made behind the
app's back (the database password, triggers switched off) is found and said in plain words.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app.core.settings import Settings
from app.main import create_app
from tests.helpers import Bearers, member_ids, start_meeting


@pytest.fixture
def c(fresh_db):
    with TestClient(create_app(Settings(database_url=fresh_db, dev_sign_in=True, seed_on_start=True))) as client:
        bearers, ids = Bearers(client), member_ids(client)
        m = start_meeting(client, bearers)
        client.put(f"/api/meetings/{m['id']}/attendance", json={"present_member_ids": list(ids.values())})
        tx = client.post("/api/transactions", json={"meeting_id": m["id"], "member_id": ids["Anita"], "savings": 300}).json()
        client.post(f"/api/transactions/{tx['id']}/confirm")
        asked = client.post("/api/assistant/ask", json={"question": "मीना को दो सौ का लोन दो"}).json()
        loan = asked["pending_action"]["id"]
        client.post(f"/api/assistant/actions/{loan}/answer", json={"decision": "yes"})
        assert bearers.approve(loan, "president", "secretary")["status"] == "executed"
        client.post(f"/api/meetings/{m['id']}/cash-count", json={"counted": 100})
        seal = client.post(f"/api/meetings/{m['id']}/seal").json()
        assert bearers.approve(seal["id"])["status"] == "executed"
        client.ids = ids
        yield client


def tamper(c, table: str, sql: str) -> None:
    """What someone with the database password could do: switch the triggers off and edit.
    (The SQL goes to the driver as written, so "collected":300 is not read as a parameter.)"""
    engine = create_engine(c.app.state.settings.database_url)
    try:
        with engine.begin() as conn:
            conn.execute(text(f'ALTER TABLE "{table}" DISABLE TRIGGER USER'))
            assert conn.exec_driver_sql(sql).rowcount >= 1
            conn.execute(text(f'ALTER TABLE "{table}" ENABLE TRIGGER USER'))
    finally:
        engine.dispose()


def check(c) -> dict:
    r = c.get("/api/books/check")
    assert r.status_code == 200
    return r.json()


def test_untouched_books_pass(c):
    out = check(c)
    assert (out["ok"], out["seals"]) == (True, 1)
    assert out["entries"] >= 3


@pytest.mark.parametrize("table, sql, problem, says", [
    ("posting", "UPDATE posting SET credit = credit + 100 WHERE credit = 300", "entry_changed", "एंट्री नंबर"),
    ("journal_entry", "UPDATE journal_entry SET narration = 'kuch aur' WHERE kind = 'turn'", "entry_changed",
     "एंट्री नंबर"),
    ("seal", "UPDATE seal SET payload = replace(payload, '\"collected\":300', '\"collected\":3000')", "seal_changed",
     "बैठक नंबर एक की मुहर"),
    ("seal", "UPDATE seal SET prev_seal_hash = 'x' || prev_seal_hash", "seal_order", "बैठक नंबर एक की मुहर"),
    ("signature", "UPDATE signature SET signature = translate(signature, 'ABCDabcd', 'BCDAbcda') "
                  "WHERE proposal_id IN (SELECT id FROM proposal WHERE kind = 'meeting_seal')", "seal_signatures",
     "बैठक नंबर एक की मुहर"),
    ("proposal", "UPDATE proposal SET payload = replace(payload, '200', '2000') WHERE kind = 'loan'",
     "approval_missing", "मंज़ूरी नहीं मिलती"),
    ("signature", "DELETE FROM signature WHERE proposal_id IN (SELECT id FROM proposal WHERE kind = 'loan') "
                  "AND role = 'secretary'", "approval_missing", "मंज़ूरी नहीं मिलती"),
])
def test_a_change_behind_the_apps_back_is_found(c, table, sql, problem, says):
    tamper(c, table, sql)
    out = check(c)
    assert (out["ok"], out["problem"]) == (False, problem)
    assert says in out["line"]["speak"] and out["line"]["speak"].endswith("हिसाब सही नहीं है।")
