"""A whole meeting through the API, the way the browser will drive it."""

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.core.settings import Settings
from tests.helpers import start_meeting


@pytest.fixture
def client(fresh_db):
    with TestClient(create_app(Settings(database_url=fresh_db, dev_sign_in=True, seed_on_start=True))) as c:
        yield c


def _members(client):
    return {m["name_roman"]: m for m in client.get("/api/group").json()["members"]}


def _start(client, present=("Sunita", "Rekha", "Meena")):
    meeting = start_meeting(client)
    ids = _members(client)
    r = client.put(f"/api/meetings/{meeting['id']}/attendance",
                   json={"present_member_ids": [ids[n]["id"] for n in present]})
    assert r.status_code == 200
    return meeting["id"], ids


def _understand(client, meeting_id, member_id, expect, text):
    r = client.post("/api/understand", json={
        "meeting_id": meeting_id, "member_id": member_id, "expect": expect,
        "alternatives": [{"text": text, "confidence": 0.9}]})
    assert r.status_code == 200, r.text
    return r.json()


def _pay(client, meeting_id, member_id, text):
    """One member's turn: understand, create pending, 'haan', confirm."""
    heard = _understand(client, meeting_id, member_id, "amounts", text)
    assert heard["result"] == "clear", heard
    tx = client.post("/api/transactions", json={
        "meeting_id": meeting_id, "member_id": member_id, "source": "browser", "transcript": text,
        **{k: heard[k] for k in ("savings", "repayment", "fine") if heard[k] is not None}}).json()
    assert _understand(client, meeting_id, member_id, "yes_no", "haan")["answer"] == "yes"
    return tx, client.post(f"/api/transactions/{tx['id']}/confirm").json()


def test_starts_with_no_keys(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    cfg = client.get("/api/config").json()
    assert cfg["providers"]["stt"]["active"] == "browser"
    assert cfg["providers"]["stt"]["options"]["sarvam"] == "key not set"
    assert cfg["providers"]["llm_helper"]["options"]["gemini"] == "key not set"
    assert "सही है?" in client.get("/api/phrases").json()["rb_question"]["speak"]
    assert len(_members(client)) == 10


def test_config_never_returns_a_key(fresh_db):
    settings = Settings(database_url=fresh_db, dev_sign_in=True, seed_on_start=True, sarvam_api_key="sk-secret-123", stt_provider="sarvam")
    with TestClient(create_app(settings)) as c:
        body = c.get("/api/config").text
    assert "sk-secret-123" not in body and '"active":"sarvam"' in body.replace(" ", "")
    assert "sk-secret-123" not in repr(settings)


def test_whole_meeting_with_cash_short(client):
    meeting_id, ids = _start(client)
    sunita = ids["Sunita"]["id"]

    heard = _understand(client, meeting_id, sunita, "amounts", "Sau bachat, paanch sau kisht")
    assert heard["line"]["speak"] == "सुनीता जी, बचत सौ रुपये, किस्त पाँच सौ रुपये, कुल छह सौ रुपये। सही है?"

    tx = client.post("/api/transactions", json={"meeting_id": meeting_id, "member_id": sunita,
                                                 "savings": 100, "repayment": 500}).json()
    assert tx["status"] == "pending"
    assert (tx["split"]["interest"], tx["split"]["principal"]) == (50, 450)
    # Nothing is saved before "haan".
    assert _members(client)["Sunita"]["savings_total"] == 2400

    done = client.post(f"/api/transactions/{tx['id']}/confirm").json()
    assert (done["member"]["savings_total"], done["member"]["loan_principal"]) == (2500, 4550)
    assert done["line"]["speak"] == "दर्ज हो गया।"

    _pay(client, meeting_id, ids["Rekha"]["id"], "सौ बचत")
    _, meena = _pay(client, meeting_id, ids["Meena"]["id"], "Bachat sau, kisht dedh sau")
    assert (meena["member"]["savings_total"], meena["member"]["loan_principal"]) == (2300, 2880)

    summary = client.get(f"/api/meetings/{meeting_id}/summary").json()
    assert summary["expected_cash"] == 950
    statuses = {m["name_roman"]: m["status"] for m in summary["members"]}
    assert statuses["Sunita"] == "confirmed" and statuses["Kiran"] == "absent"

    counted = _understand(client, meeting_id, None, "cash_count", "aath sau pachaas")["answer"]
    cash = client.post(f"/api/meetings/{meeting_id}/cash-count", json={"counted": counted}).json()
    assert (cash["expected"], cash["counted"], cash["difference"], cash["matches"]) == (950, 850, 100, False)
    assert cash["line"]["speak"] == "नौ सौ पचास होना चाहिए, आपने आठ सौ पचास बताया। अंतर सौ रुपये।"

    csv_text = client.get(f"/api/meetings/{meeting_id}/export.csv").text
    assert csv_text.splitlines()[0] == "date,group,member,savings,interest,principal,fine,status"
    assert ",Jai Maa Durga SHG,Sunita,100,50,450,0,confirmed" in csv_text

    ok = client.post(f"/api/meetings/{meeting_id}/cash-count", json={"counted": 950}).json()
    assert ok["matches"] and ok["line"]["speak"] == "हिसाब मिल गया।"


def test_correction_keeps_history(client):
    meeting_id, ids = _start(client)
    sunita = ids["Sunita"]["id"]
    tx = client.post("/api/transactions", json={"meeting_id": meeting_id, "member_id": sunita,
                                                 "savings": 100, "repayment": 500}).json()
    assert _understand(client, meeting_id, sunita, "yes_no", "nahi")["answer"] == "no"
    field = _understand(client, meeting_id, sunita, "field", "kisht")
    assert field["answer"] == "repayment" and field["line"]["speak"] == "सही रकम बोलिए।"
    amount = _understand(client, meeting_id, sunita, "one_amount", "chaar sau")["answer"]

    fixed = client.post(f"/api/transactions/{tx['id']}/correct",
                        json={"field": "repayment", "amount": amount}).json()
    assert fixed["repayment"] == 400 and "किस्त चार सौ रुपये" in fixed["read_back"]["speak"]

    done = client.post(f"/api/transactions/{fixed['id']}/confirm").json()
    assert done["member"]["loan_principal"] == 4650

    # The ₹500 (50 interest + 450 principal) stays in the CSV-backing rows as corrected:
    # the cash check against 500 is off, so Sunita is listed for a recheck.
    cash = client.post(f"/api/meetings/{meeting_id}/cash-count", json={"counted": 600}).json()
    assert cash["expected"] == 500 and cash["recheck_member_ids"] == [sunita]
    statuses = {m["name_roman"]: m["status"] for m in
                client.get(f"/api/meetings/{meeting_id}/summary").json()["members"]}
    assert statuses["Sunita"] == "recheck"


def test_reload_resumes_the_open_meeting(client):
    meeting_id, ids = _start(client)
    again = start_meeting(client)
    assert again["id"] == meeting_id and again["resumed"] is True
    assert ids["Sunita"]["id"] in again["present_member_ids"]


def test_understand_failure_paths(client):
    meeting_id, ids = _start(client)
    rekha, sunita = ids["Rekha"]["id"], ids["Sunita"]["id"]
    # A total is split by definition: Sunita has a loan, so bachat 100 then kisht 500, straight to the read-back.
    split = _understand(client, meeting_id, sunita, "amounts", "छह सौ")
    assert (split["result"], split["savings"], split["repayment"]) == ("clear", 100, 500)
    assert split["line"]["speak"] == "सुनीता जी, बचत सौ रुपये, किस्त पाँच सौ रुपये, कुल छह सौ रुपये। सही है?"
    # Rekha has no loan, so there's no kisht: the whole amount is her bachat, explained first.
    rekha_kisht = _understand(client, meeting_id, rekha, "amounts", "सौ बचत पाँच सौ किस्त")
    assert (rekha_kisht["savings"], rekha_kisht["repayment"]) == (600, None)
    assert "no_loan_kisht_to_bachat" in rekha_kisht["unusual"] and rekha_kisht["result"] == "unusual"
    assert rekha_kisht["line"]["speak"].startswith("रेखा जी का कोई लोन नहीं है, इसलिए पूरी रकम बचत में जाएगी।")
    # And the same rule holds if the keypad sends a kisht for her: nothing is lost.
    tx = client.post("/api/transactions", json={"meeting_id": meeting_id, "member_id": rekha, "savings": 100, "repayment": 500}).json()
    assert (tx["savings"], tx["repayment"]) == (600, 0) and "no_loan_kisht_to_bachat" in tx["unusual"]
    two = _understand(client, meeting_id, rekha, "amounts", "सुनीता सौ बचत रेखा सौ बचत")
    assert two["result"] == "two_speakers" and two["line"]["speak"] == "एक-एक करके बोलिए।"
    empty = client.post("/api/understand", json={"meeting_id": meeting_id, "member_id": rekha,
                                                 "expect": "amounts", "alternatives": []}).json()
    assert empty["result"] == "too_noisy"
    low = client.post("/api/understand", json={
        "meeting_id": meeting_id, "member_id": rekha, "expect": "amounts",
        "alternatives": [{"text": "सौ बचत", "confidence": 0.4}]}).json()
    assert low["result"] == "unclear" and low["line"]["speak"] == "मैंने शायद बचत सौ रुपये सुना। सही है?"
    loan = _understand(client, meeting_id, sunita, "balance_question", "मेरा बाकी बताओ")
    assert loan["answer"] == "loan" and "पाँच हज़ार" in loan["line"]["speak"]


def test_errors_share_one_shape(client):
    meeting_id, ids = _start(client)
    sunita = ids["Sunita"]["id"]
    bad = client.post("/api/transactions", json={"meeting_id": meeting_id, "member_id": sunita,
                                                  "savings": 100.5})
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "invalid_request"
    also_bad = client.post("/api/transactions", json={"meeting_id": meeting_id, "member_id": sunita,
                                                       "savings": "100"})
    assert also_bad.status_code == 422

    absent = client.post("/api/transactions", json={"meeting_id": meeting_id,
                                                     "member_id": ids["Kiran"]["id"], "savings": 100})
    assert absent.status_code == 409 and absent.json()["error"]["code"] == "not_present"

    tx, _ = _pay(client, meeting_id, sunita, "सौ बचत")
    again = client.post(f"/api/transactions/{tx['id']}/confirm")
    assert again.status_code == 409 and again.json()["error"]["code"] == "not_pending"

    assert client.get("/api/nope").json()["error"]["code"] == "not_found"
    stt = client.post("/api/stt", data={"provider": "sarvam"})
    assert stt.status_code == 503 and stt.json()["error"]["code"] == "key_not_set"


def test_reset_demo_restores_everything(client):
    meeting_id, ids = _start(client)
    _pay(client, meeting_id, ids["Sunita"]["id"], "Sau bachat, paanch sau kisht")
    assert _members(client)["Sunita"]["savings_total"] == 2500
    reset = client.post("/api/demo/reset").json()
    assert {m["name_roman"]: m["savings_total"] for m in reset["members"]}["Sunita"] == 2400
    assert client.post("/api/meetings", json={}).json()["resumed"] is False
