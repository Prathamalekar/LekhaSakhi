"""The group's limit on one amount (bylaws `max_amount`, `registry.check_amount`): an amount above
it is refused aloud, never saved; without a limit nothing changes."""

import pytest
from fastapi.testclient import TestClient

from app.core.settings import Settings
from app.core.time import today
from app.main import create_app
from app.registry.bylaws import Rules
from tests.helpers import start_meeting
from tests.test_api_flow import _members


@pytest.fixture
def client(fresh_db):
    with TestClient(create_app(Settings(database_url=fresh_db, dev_sign_in=True, seed_on_start=True))) as c:
        yield c


def test_an_amount_above_the_groups_limit_is_refused_aloud(client):
    assert Rules().max_amount == 0                                   # no limit unless the group sets one
    meeting = start_meeting(client)
    her = next(iter(_members(client).values()))
    big = client.post("/api/transactions", json={"meeting_id": meeting["id"], "member_id": her["id"],
                                                 "savings": 50_000})
    assert big.status_code == 200, big.text                          # no limit yet: questioned, not refused

    group_id = client.get("/api/group").json()["id"]
    r = client.post(f"/api/groups/{group_id}/bylaws", json={"rules": {"max_amount": 5000},
                                                            "effective_from": today().isoformat(),
                                                            "resolution": "Ek baar mein paanch hazaar tak"})
    assert r.status_code == 200, r.text
    refused = client.post("/api/transactions", json={"meeting_id": meeting["id"], "member_id": her["id"],
                                                     "savings": 50_000})
    assert refused.status_code == 422
    error = refused.json()["error"]
    assert error["code"] == "above_limit" and "पाँच हज़ार रुपये" in error["speak"] and "5,000" in error["show"]
    fine = client.post("/api/transactions", json={"meeting_id": meeting["id"], "member_id": her["id"],
                                                  "savings": 100})
    assert fine.status_code == 200, fine.text

    expense = client.post(f"/api/meetings/{meeting['id']}/group-transactions",
                          json={"kind": "grant", "amount": 9000, "purpose": "RF"})
    assert expense.json()["error"]["code"] == "above_limit"
    bad = client.post(f"/api/groups/{group_id}/bylaws", json={"rules": {"max_amount": -1},
                                                              "effective_from": today().isoformat(),
                                                              "resolution": "galat"})
    assert (bad.status_code, bad.json()["error"]["code"]) == (422, "bylaws_whole_rupees")
