"""import_cutoff_sheet: the registry's acceptance check. An imported cut-off sheet reads back
with the same totals, and after the CRP and two office bearers verify it and the office bearers
seal it, the books hold exactly those totals and "Hisaab jaanchiye" passes."""

import pytest
from fastapi.testclient import TestClient

from app.core.settings import Settings
from app.main import create_app
from tests.helpers import WITH_CONSENT, Bearers, member_ids
from tests.identity.phones import add_crp, sign_as

NAMES = ("Asha", "Bimla", "Chanda", "Durga")


@pytest.fixture
def client(fresh_db):
    app = create_app(Settings(database_url=fresh_db, dev_sign_in=True))
    with TestClient(app) as c:
        c.post("/api/demo/reset", json={"with_demo": False})
        c.post("/api/group", json={"name": "Purana Samooh", "savings_per_meeting": 100})
        for name in NAMES:
            assert c.post("/api/members", json={**WITH_CONSENT, "name_roman": name}).status_code == 200
        c.bearers = Bearers(c)          # Asha, Bimla and Chanda become the office bearers
        c.crp = add_crp(c)
        yield c


def sheet(client) -> dict:
    ids = member_ids(client)
    return {"cutoff_date": "2026-11-30", "earnings": 1250, "rows": [
        {"member_id": ids["Asha"], "savings": {"compulsory": 2400, "voluntary": 300}},
        {"name": "bimla", "savings": {"compulsory": 2400, "health_savings": 120},
         "loans": [{"disbursed_on": "2026-05-10", "amount": 10000, "rate_percent_per_month": 1, "instalments": 10,
                    "purpose": "Bakri", "repaid": 4000, "outstanding": 6000, "overdue": 1000}]},
        {"name": "Chanda", "savings": {"compulsory": 2000}},
        {"name": "Durga", "savings": {"compulsory": 1800},
         "loans": [{"disbursed_on": "2026-08-01", "amount": 3000, "rate_percent_per_month": 2, "instalments": 6,
                    "purpose": "Beej", "repaid": 500, "outstanding": 2500, "overdue": 0}]},
    ]}


def confirm_all(client, body: dict) -> dict:
    for row in body["rows"]:
        body = client.post(f"/api/cutoff-sheets/{body['id']}/rows/{row['row']}/confirm", json={"said": "haan"}).json()
    return body


def test_a_cut_off_sheet_reads_back_and_reaches_the_books_with_the_same_totals(client):
    r = client.post("/api/cutoff-sheets", json=sheet(client))
    assert r.status_code == 200, r.text
    body = r.json()
    expected = {"members": 4, "savings": 9020, "loans": 2, "loan_outstanding": 8500, "loan_overdue": 1000,
                "earnings": 1250, "savings_by_type": {"compulsory": 8600, "health_savings": 120, "voluntary": 300}}
    assert body["totals"] == expected
    assert body["totals_line"]["show"] == ("30 Nov 2026 tak: 4 sadasya, kul bachat ₹9,020, loan baaki ₹8,500, "
                                           "pehle ki kamai ₹1,250.")
    assert body["rows"][1]["line"]["show"] == "Bimla ji: bachat ₹2,520, 1 loan, baaki ₹6,000. Sahi hai?"
    # Read back: each row's own line sums to the sheet's totals.
    assert sum(sum(r["savings"].values()) for r in body["rows"]) == expected["savings"]

    early = client.post(f"/api/cutoff-sheets/{body['id']}/submit")
    assert early.json()["error"]["code"] == "cutoff_unconfirmed"
    body = confirm_all(client, body)
    assert all(r["confirmed"] for r in body["rows"])
    p = client.post(f"/api/cutoff-sheets/{body['id']}/submit").json()
    assert p["kind"] == "cutoff" and p["required_count"] == 3
    assert "9,020" in p["read_back"]["show"]

    # Nothing in the books until the CRP and two office bearers sign.
    assert client.get("/api/group").json()["khata"]["savings"] == 0
    client.bearers.sign(p["id"], "president")
    client.bearers.sign(p["id"], "secretary")
    assert client.get(f"/api/proposals/{p['id']}").json()["status"] == "waiting"      # the CRP has not signed
    done = sign_as(client, p["id"], *client.crp)
    assert done["status"] == "executed", done

    khata = client.get("/api/group").json()["khata"]
    assert (khata["savings"], khata["loans_out"], khata["earnings"]) == (9020, 8500, 1250)
    members = {m["name_roman"]: (m["savings_total"], m["loan_principal"]) for m in client.get("/api/group").json()["members"]}
    assert members == {"Asha": (2700, 0), "Bimla": (2520, 6000), "Chanda": (2000, 0), "Durga": (1800, 2500)}

    # The office bearers seal the cut-off meeting; the seal covers the sheet's hash.
    seal = client.get(f"/api/proposals/{done['result']['seal_proposal_id']}").json()
    assert seal["kind"] == "meeting_seal" and seal["payload"]["type"] == "cutoff"
    assert seal["payload"]["cutoff_sheet_hash"] == body["sheet_hash"]
    client.bearers.approve(seal["id"])
    assert client.get(f"/api/proposals/{seal['id']}").json()["status"] == "executed"
    check = client.get("/api/books/check").json()
    assert check["ok"] is True, check

    again = client.post("/api/cutoff-sheets", json=sheet(client))
    assert again.json()["error"]["code"] == "books_sealed"


def test_a_wrong_row_a_bad_loan_and_a_member_with_balance_are_refused(client):
    bad = sheet(client)
    bad["rows"][1]["loans"][0]["outstanding"] = 5000           # 10,000 - 4,000 is 6,000
    r = client.post("/api/cutoff-sheets", json=bad)
    assert r.json()["error"]["code"] == "cutoff_loan_bad" and "2" in r.json()["error"]["show"]
    unknown = sheet(client)
    unknown["rows"][0] = {"name": "Nobody", "savings": {"compulsory": 10}}
    assert client.post("/api/cutoff-sheets", json=unknown).json()["error"]["code"] == "cutoff_member_unknown"
    twice = sheet(client)
    twice["rows"].append({"name": "Asha", "savings": {"compulsory": 1}})
    assert client.post("/api/cutoff-sheets", json=twice).json()["error"]["code"] == "cutoff_duplicate"

    body = client.post("/api/cutoff-sheets", json=sheet(client)).json()
    wrong = client.post(f"/api/cutoff-sheets/{body['id']}/rows/2/confirm", json={"said": "nahi, galat hai"})
    assert wrong.json()["error"]["code"] == "cutoff_row_wrong"
    assert client.post("/api/cutoff-sheets", json=sheet(client)).json()["error"]["code"] == "cutoff_open"
    client.post(f"/api/cutoff-sheets/{body['id']}/cancel")

    client.post("/api/members", json={**WITH_CONSENT, "name_roman": "Esha", "savings_total": 500})
    with_balance = sheet(client)
    with_balance["rows"].append({"name": "Esha", "savings": {"compulsory": 500}})
    assert client.post("/api/cutoff-sheets", json=with_balance).json()["error"]["code"] == "cutoff_member_has_balance"
