"""The ledger routes on the demo group, after a real turn: every book and statement answers and ties."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.settings import Settings
from app.core.time import today
from app.main import create_app
from tests.helpers import member_ids, start_meeting
from tests.test_api_flow import _pay


@pytest.fixture
def client(fresh_db):
    with TestClient(create_app(Settings(database_url=fresh_db, dev_sign_in=True, seed_on_start=True))) as c:
        yield c


def test_books_and_statements_after_a_turn(client):
    meeting, ids = start_meeting(client), member_ids(client)
    _pay(client, meeting["id"], ids["Meena"], "सौ बचत")
    assert {a["code"] for a in client.get("/api/ledger/accounts").json()} >= {"cash", "equity:surplus", "investment"}

    cash = client.get("/api/ledger/cash-book").json()
    assert cash["opening"] + cash["total_in"] - cash["total_out"] == cash["closing"]
    assert any(r["kind"] == "turn" and r["money_in"] == 100 for r in cash["rows"])
    assert client.get("/api/ledger/bank-book").status_code == 200
    assert client.get("/api/ledger/loan-ledger").status_code == 200
    assert client.get("/api/ledger/general-ledger", params={"account": "cash"}).json()[0]["closing"] == cash["closing"]

    tb = client.get("/api/ledger/trial-balance").json()
    bs = client.get("/api/ledger/balance-sheet").json()
    rp = client.get("/api/ledger/receipts-and-payments").json()
    ie = client.get("/api/ledger/income-and-expenditure").json()
    assert tb["balanced"] and bs["balanced"] and rp["ties"] and "surplus" in ie
    liquid = sum(x["amount"] for x in bs["assets"] if x["label"] in ("cash", "bank"))
    assert rp["closing"] == liquid

    pos = client.get(f"/api/ledger/positions/{ids['Meena']}").json()
    assert {"savings", "loan", "dividend", "interest_due", "fines_due", "savings_total"} <= set(pos)
    assert client.get("/api/ledger/rebuild").json()["matches"] is True


def test_refusals_carry_a_spoken_reason(client):
    meeting, ids = start_meeting(client), member_ids(client)
    now = today()
    this_month = now.replace(day=1).isoformat()
    for body, code in (({"kind": "month", "start": this_month}, "period_not_over"),
                       ({"kind": "month", "start": now.replace(day=2).isoformat()}, "bad_period"),
                       ({"kind": "week", "start": this_month}, "bad_period")):
        r = client.post("/api/ledger/periods", json=body)
        assert r.json()["error"]["code"] == code and r.json()["error"]["speak"], r.text
    r = client.post("/api/ledger/share-out", json={"year_start": "2025-04-01", "meeting_id": meeting["id"]})
    assert r.status_code == 409 and r.json()["error"]["code"] == "year_not_closed"
    r = client.post(f"/api/members/{ids['Meena']}/settlement", json={"meeting_id": meeting["id"]})
    assert r.status_code == 409 and r.json()["error"]["code"] == "not_leaving"
    bad = client.get("/api/ledger/cash-book", params={"start": now.isoformat(), "end": (now - timedelta(days=3)).isoformat()})
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "bad_dates"
    assert client.get("/api/ledger/general-ledger", params={"account": "nope"}).status_code == 404


def test_the_daily_fingerprint_route(client):
    yesterday = (today() - timedelta(days=1)).isoformat()
    first = client.post(f"/api/ledger/fingerprints/{yesterday}").json()
    assert set(first) == {"day", "root", "seal_count", "matches"} and first["matches"] is True
    assert client.post(f"/api/ledger/fingerprints/{yesterday}").json() == first
    r = client.post(f"/api/ledger/fingerprints/{today().isoformat()}")
    assert r.status_code == 409 and r.json()["error"]["code"] == "day_not_over"
