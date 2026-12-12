"""`resolve_conflict` for profiles: every change is a version with history; an edit that started from an
older version does not overwrite a field another edit changed since: that field waits for a person to
choose, and the rest is saved."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from sqlmodel import select

from app.core.database import SYSTEM, scoped_session
from app.core.settings import Settings
from app.main import create_app
from app.registry.models import MemberChange
from tests.helpers import member_ids


@pytest.fixture
def c(fresh_db):
    with TestClient(create_app(Settings(database_url=fresh_db, dev_sign_in=True, seed_on_start=True))) as client:
        yield client


def history(client, member_id: str) -> list[dict]:
    with scoped_session(client.app.state.engine, SYSTEM) as s:
        rows = s.exec(select(MemberChange).where(MemberChange.member_id == member_id).order_by(MemberChange.version)).all()
        return [{"version": r.version, "fields": json.loads(r.fields)} for r in rows]


def test_each_change_is_a_version_with_history_and_no_change_is_none(c):
    meena = member_ids(c)["Meena"]
    url = f"/api/members/{meena}/profile"
    start = c.get(url).json()["version"]
    out = c.patch(url, json={"phones": ["9876543210"], "nominee_name": "Ramu"}).json()
    assert out["version"] == start + 1 and out["conflict_id"] is None
    assert c.patch(url, json={"nominee_name": "Ramu"}).json()["version"] == start + 1     # nothing changed
    last = history(c, meena)[-1]
    assert last["version"] == start + 1
    assert last["fields"]["phones"] == {"from": [], "to": ["9876543210"]}
    assert last["fields"]["nominee_name"]["to"] == "Ramu"


def test_a_clash_on_one_field_is_held_and_the_rest_is_saved(c):
    meena = member_ids(c)["Meena"]
    url = f"/api/members/{meena}/profile"
    base = c.get(url).json()["version"]
    first = c.patch(url, json={"base_version": base, "phones": ["9876543210"]}).json()     # the console
    assert first["conflict_id"] is None
    second = c.patch(url, json={"base_version": base, "phones": ["9123456780"], "nominee_name": "Sita"}).json()
    assert second["conflict_id"] and second["phones"] == ["9876543210"]                    # not overwritten
    assert second["nominee_name"] == "Sita"                                                # no clash: saved

    (held,) = c.get("/api/profile-conflicts").json()
    assert held["member_name"] == "Meena" and held["base_version"] == base
    assert held["fields"] == {"phones": {"current": ["9876543210"], "proposed": ["9123456780"]}}

    chosen = c.post(f"/api/profile-conflicts/{held['id']}/resolve", json={"keep": "proposed"})
    assert chosen.status_code == 200, chosen.text
    assert chosen.json()["phones"] == ["9123456780"] and chosen.json()["version"] == second["version"] + 1
    assert c.get("/api/profile-conflicts").json() == []
    again = c.post(f"/api/profile-conflicts/{held['id']}/resolve", json={"keep": "current"})
    assert again.status_code == 409 and again.json()["error"]["code"] == "conflict_settled"


def test_the_same_value_twice_or_an_untouched_field_is_no_clash(c):
    meena = member_ids(c)["Meena"]
    url = f"/api/members/{meena}/profile"
    base = c.get(url).json()["version"]
    c.patch(url, json={"base_version": base, "phones": ["9876543210"]})
    same = c.patch(url, json={"base_version": base, "phones": ["98765 43210".replace(" ", "")], "relation_name": "Mohan"}).json()
    assert same["conflict_id"] is None and same["relation_name"] == "Mohan"
    kept = c.patch(url, json={"base_version": base, "phones": ["9000000001"]}).json()
    (held,) = c.get("/api/profile-conflicts").json()
    assert kept["conflict_id"] == held["id"]
    assert c.post(f"/api/profile-conflicts/{held['id']}/resolve", json={"keep": "current"}).json()["phones"] == ["9876543210"]
    assert c.post(f"/api/profile-conflicts/{held['id']}/resolve", json={"keep": "maybe"}).status_code == 409


def test_without_a_base_version_the_latest_edit_wins(c):
    meena = member_ids(c)["Meena"]
    url = f"/api/members/{meena}/profile"
    c.patch(url, json={"phones": ["9876543210"]})
    assert c.patch(url, json={"phones": ["9123456780"]}).json()["phones"] == ["9123456780"]
    assert c.get("/api/profile-conflicts").json() == []
