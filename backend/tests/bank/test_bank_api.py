"""The bank routes on the demo group: a deposit read back and confirmed, a withdrawal paid only
after two office bearers sign, a passbook page and a statement file, reconciliation with tasks,
the balance check, and a UPI payment heard and confirmed."""

import base64
import secrets

import pytest
from fastapi.testclient import TestClient

from app.core.settings import Settings
from app.core.time import today
from app.main import create_app
from tests.helpers import bearers_of, start_meeting
from tests.test_api_flow import _members

KEY = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode()


@pytest.fixture
def client(fresh_db):
    settings = Settings(database_url=fresh_db, dev_sign_in=True, seed_on_start=True, field_encryption_key=KEY)
    with TestClient(create_app(settings)) as c:
        yield c


def _ok(r):
    assert r.status_code == 200, r.text
    return r.json()


def test_the_bank_from_deposit_to_reconciliation_and_upi(client):
    meeting = start_meeting(client)
    group_id = client.get("/api/group").json()["id"]
    account = _ok(client.post(f"/api/groups/{group_id}/bank-accounts", json={
        "bank_name": "SBI", "branch": "Rampur", "ifsc": "SBIN0001234", "number": "123456789012"}))
    assert account["is_primary"] and account["upi_address"] is None
    day = today().isoformat()

    asked = _ok(client.post("/api/bank/transactions", json={"account_id": account["id"], "kind": "deposit",
                                                            "amount": 2000}))
    assert asked["transaction"]["status"] == "pending" and asked["line"]["speak"].endswith("सही है?")
    tx = _ok(client.post(f"/api/bank/transactions/{asked['transaction']['id']}/answer", json={"said": "haan"}))
    assert tx["status"] == "posted"
    assert _ok(client.get("/api/bank/accounts"))[0]["book_balance"] == 2000

    out = _ok(client.post("/api/bank/transactions", json={"account_id": account["id"], "kind": "withdrawal",
                                                          "amount": 500, "meeting_id": meeting["id"]}))
    proposed = _ok(client.post(f"/api/bank/transactions/{out['transaction']['id']}/answer", json={"said": "haan"}))
    assert proposed["status"] == "proposed" and proposed["proposal"]["kind"] == "bank_withdrawal"
    bearers_of(client).approve(proposed["proposal"]["id"], "president", "secretary")
    assert _ok(client.post(f"/api/proposals/{proposed['proposal']['id']}/execute"))["status"] == "executed"
    assert _ok(client.get("/api/bank/accounts"))[0]["book_balance"] == 1500

    photo = client.post(f"/api/bank/accounts/{account['id']}/passbook",
                        files={"photo": ("p.jpg", b"\xff\xd8photo", "image/jpeg")})
    assert photo.status_code == 503 and photo.json()["error"]["code"] == "ocr_not_running"
    page = _ok(client.post(f"/api/bank/accounts/{account['id']}/passbook-text",
                           json={"text": f"{day} BY CASH 2,000.00 2,000.00\n{day} INT 12.00 2,012.00"}))
    assert [r["status"] for r in page["rows"]] == ["candidate", "candidate"] and "line" in page["rows"][0]
    waiting = _ok(client.get(f"/api/bank/accounts/{account['id']}/rows", params={"status": "candidate"}))
    assert [w["line"]["speak"] for w in waiting] == [r["line"]["speak"] for r in page["rows"]]   # read back from the list too
    for row in page["rows"]:
        assert _ok(client.post(f"/api/bank/rows/{row['id']}/answer", json={"said": "haan"}))["status"] == "open"

    csv = f"Date,Narration,Debit,Credit,Balance\n{day},CASH WDL,500.00,,1512.00\n".encode()
    imported = _ok(client.post(f"/api/bank/accounts/{account['id']}/statement",
                               files={"file": ("s.csv", csv, "text/csv")}))
    assert imported["added"] == 1 and "नई" in imported["line"]["speak"]

    result = _ok(client.post(f"/api/bank/accounts/{account['id']}/reconcile", json={"start": day, "end": day}))
    assert len(result["matched"]) == 2 and len(result["unmatched_bank"]) == 1    # the interest is not in the books
    assert result["statement_rows"] == 3 and result["difference"] == 0
    tasks = _ok(client.get("/api/bank/tasks"))
    assert [t["kind"] for t in tasks] == ["unmatched_line"]
    _ok(client.post(f"/api/bank/tasks/{tasks[0]['id']}/done", json={"note": "interest, to record"}))

    check = _ok(client.post(f"/api/bank/accounts/{account['id']}/balance-check", json={"stated": 1512}))
    assert check["difference"] == 12 and "ज़्यादा" in check["line"]["speak"]

    member = next(iter(_members(client).values()))
    refused = client.post("/api/bank/upi-requests", json={"member_id": member["id"], "amount": 100})
    assert refused.status_code == 409
    _ok(client.put(f"/api/bank-accounts/{account['id']}/upi", json={"address": "ashashg@sbi"}))
    asked = _ok(client.post("/api/bank/upi-requests", json={"member_id": member["id"], "amount": 100}))
    assert asked["link"].startswith("upi://pay?pa=ashashg%40sbi")
    csv = f"Date,Narration,Ref No,Debit,Credit,Balance\n{day},UPI CREDIT,UTR555555555555,,100.00,1612.00\n"
    _ok(client.post(f"/api/bank/accounts/{account['id']}/statement", files={"file": ("u.csv", csv.encode(), "text/csv")}))
    heard = _ok(client.post("/api/bank/upi-credits/match", json={"reference": "UTR555555555555"}))
    waiting = _ok(client.get("/api/bank/upi-requests", params={"member_id": member["id"]}))
    assert waiting[0]["status"] == "heard" and waiting[0]["line"]["speak"] == heard["line"]["speak"]   # she hears it too
    assert heard["request"]["status"] == "heard" and heard["line"]["speak"].endswith("सही है?")
    paid = _ok(client.post(f"/api/bank/upi-requests/{asked['request']['id']}/answer", json={"said": "haan"}))
    assert paid["status"] == "paid"
    assert _ok(client.get("/api/bank/accounts"))[0]["book_balance"] == 1600
