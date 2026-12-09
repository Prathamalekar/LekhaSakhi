"""First run: the app starts empty, the user creates a group, adds members, and starts meetings."""

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.core.settings import Settings
from tests.helpers import WITH_CONSENT, Bearers, start_meeting


def _office_bearers(client):
    """Three more members, appointed office bearers with their phones (Asha stays a plain member)."""
    for name in ("Lata", "Uma", "Kiran"):
        client.post("/api/members", json={**WITH_CONSENT, "name_roman": name})
    return Bearers(client, {"president": "Lata", "secretary": "Uma", "treasurer": "Kiran"})


@pytest.fixture
def client(fresh_db):
    with TestClient(create_app(Settings(database_url=fresh_db, dev_sign_in=True))) as c:   # default: no demo data
        yield c


def test_starts_empty_until_a_group_is_created(client):
    r = client.get("/api/group")
    assert r.status_code == 404 and r.json()["error"]["code"] == "no_group"
    g = client.post("/api/group", json={"name": "Lakshmi SHG", "savings_per_meeting": 200,
                                       "interest_rate_percent_per_month": 2}).json()
    assert (g["name"], g["savings_per_meeting"], g["members"]) == ("Lakshmi SHG", 200, [])
    renamed = client.post("/api/group", json={"name": "Lakshmi Mahila SHG"}).json()
    assert renamed["id"] == g["id"] and renamed["name"] == "Lakshmi Mahila SHG"


def test_add_and_remove_members(client):
    client.post("/api/group", json={"name": "Lakshmi SHG"})
    asha = client.post("/api/members", json={**WITH_CONSENT, "name_roman": "Asha", "name_devanagari": "आशा",
                                             "savings_total": 500, "loan_principal": 2000}).json()
    assert (asha["name_devanagari"], asha["savings_total"], asha["interest_due"]) == ("आशा", 500, 20)
    lata = client.post("/api/members", json={**WITH_CONSENT, "name_roman": "  Lata  "}).json()
    assert (lata["name_roman"], lata["name_devanagari"]) == ("Lata", "लता")   # Devanagari made from the English name

    dup = client.post("/api/members", json={**WITH_CONSENT, "name_roman": "asha"})
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "duplicate_member"
    bad = client.post("/api/members", json={**WITH_CONSENT, "name_roman": "Uma", "savings_total": 10.5})
    assert bad.status_code == 422

    assert client.delete(f"/api/members/{lata['id']}").json() == {"ok": True}
    assert [m["name_roman"] for m in client.get("/api/group").json()["members"]] == ["Asha"]


def test_member_with_history_cannot_be_removed(client):
    client.post("/api/group", json={"name": "Lakshmi SHG"})
    asha = client.post("/api/members", json={**WITH_CONSENT, "name_roman": "Asha", "name_devanagari": "आशा"}).json()
    meeting = start_meeting(client, _office_bearers(client))
    tx = client.post("/api/transactions", json={"meeting_id": meeting["id"], "member_id": asha["id"],
                                                 "savings": 100}).json()
    client.post(f"/api/transactions/{tx['id']}/confirm")
    r = client.delete(f"/api/members/{asha['id']}")
    assert r.status_code == 409 and r.json()["error"]["code"] == "has_history"


def test_new_meeting_closes_the_open_one(client):
    client.post("/api/group", json={"name": "Lakshmi SHG"})
    asha = client.post("/api/members", json={**WITH_CONSENT, "name_roman": "Asha", "name_devanagari": "आशा"}).json()
    bearers = _office_bearers(client)
    first = start_meeting(client, bearers)
    tx = client.post("/api/transactions", json={"meeting_id": first["id"], "member_id": asha["id"],
                                                 "savings": 100}).json()
    client.post(f"/api/transactions/{tx['id']}/confirm")
    assert client.post("/api/meetings", json={}).json()["resumed"] is True

    second = start_meeting(client, bearers, start_new=True)
    assert second["id"] != first["id"] and second["resumed"] is False
    meetings = client.get("/api/meetings").json()
    assert [m["id"] for m in meetings] == [second["id"], first["id"]]
    assert meetings[1]["status"] == "closed" and meetings[1]["confirmed_total"] == 100
    assert meetings[1]["members_paid"] == 1
    # Her balance from the first meeting stays.
    assert {m["name_roman"]: m["savings_total"] for m in client.get("/api/group").json()["members"]}["Asha"] == 100


def test_start_over_and_demo_group(client):
    client.post("/api/group", json={"name": "Lakshmi SHG"})
    demo = client.post("/api/demo/reset", json={"with_demo": True}).json()
    assert demo["name"] == "Jai Maa Durga SHG" and len(demo["members"]) == 10
    assert client.post("/api/demo/reset", json={"with_demo": False}).json() is None
    assert client.get("/api/group").json()["error"]["code"] == "no_group"
