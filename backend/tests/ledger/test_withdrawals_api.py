"""POST /meetings/{id}/withdrawals: savings handed back from one type of her savings. A draft
until she says "haan" herself, then two office bearers sign; only then does the money move."""

import pytest
from fastapi.testclient import TestClient

from app.core.settings import Settings
from app.main import create_app
from tests.helpers import OFFICE_BEARERS, bearers_of, start_meeting


@pytest.fixture
def client(fresh_db):
    with TestClient(create_app(Settings(database_url=fresh_db, dev_sign_in=True, seed_on_start=True))) as c:
        yield c


def _her(client) -> tuple[str, dict]:
    members = client.get("/api/group").json()["members"]
    her = next(m for m in members if m["name_roman"] not in OFFICE_BEARERS.values() and m["savings_total"] >= 200)
    return her["id"], client.get(f"/api/ledger/positions/{her['id']}").json()


def test_her_savings_come_back_only_after_her_haan_and_two_signatures(client):
    meeting = start_meeting(client)
    member_id, before = _her(client)
    url = f"/api/v1/meetings/{meeting['id']}/withdrawals"
    p = client.post(url, json={"member_id": member_id, "amount": 100, "savings_type": "compulsory"}).json()
    assert (p["kind"], p["status"], p["needs_consent"], p["required_count"]) == ("withdrawal", "draft", True, 2)
    assert "अनिवार्य बचत" in p["read_back"]["speak"]
    assert p["payload"] == {"member_id": member_id, "amount": 100, "savings_type": "compulsory"}
    assert client.get(f"/api/ledger/positions/{member_id}").json() == before          # nothing moved yet

    waiting = client.post(f"/api/proposals/{p['id']}/consent", json={"said": "haan"}).json()
    assert waiting["status"] == "waiting"
    done = bearers_of(client).approve(p["id"], "president", "secretary")
    assert done["status"] == "executed"
    after = client.get(f"/api/ledger/positions/{member_id}").json()
    assert after["savings"]["compulsory"] == before["savings"]["compulsory"] - 100
    assert after["savings_total"] == before["savings_total"] - 100


def test_a_withdrawal_is_checked_against_that_type_of_savings(client):
    meeting = start_meeting(client)
    member_id, before = _her(client)
    url = f"/api/v1/meetings/{meeting['id']}/withdrawals"
    too_much = client.post(url, json={"member_id": member_id, "amount": before["savings"]["compulsory"] + 10})
    assert (too_much.status_code, too_much.json()["error"]["code"]) == (409, "not_enough_savings")
    assert "अनिवार्य बचत" in too_much.json()["error"]["speak"]
    voluntary = before["savings"].get("voluntary", 0)
    none_left = client.post(url, json={"member_id": member_id, "amount": voluntary + 10, "savings_type": "voluntary"})
    assert (none_left.status_code, none_left.json()["error"]["code"]) == (409, "not_enough_savings")
    unknown = client.post(url, json={"member_id": member_id, "amount": 10, "savings_type": "gold"})
    assert (unknown.status_code, unknown.json()["error"]["code"]) == (422, "savings_type_unknown")
    not_rupees = client.post(url, json={"member_id": member_id, "amount": 10.5})
    assert not_rupees.status_code == 422
