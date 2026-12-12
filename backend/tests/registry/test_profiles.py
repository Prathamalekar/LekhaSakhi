"""create_group, update_group, submit_for_approval, record_lokos_code, link_to_federation,
find_location and set_office_bearers, through the API."""

import base64
import secrets

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.settings import Settings
from app.main import create_app
from tests.helpers import bearers_of
from tests.registry.places import BLOCK, GP, VILLAGE, load_places

KEY = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode()
SHG = {"kind": "shg", "name": "Sundarpur Mahila SHG", "shg_type": "new", "formation_date": "2024-04-01",
       "promoted_by": "srlm", "address": "Ward 3, Sundarpur", "lgd_code": VILLAGE}


@pytest.fixture
def client(fresh_db):
    app = create_app(Settings(database_url=fresh_db, dev_sign_in=True, field_encryption_key=KEY))
    with TestClient(app) as c:
        c.post("/api/demo/reset", json={"with_demo": True})
        load_places(app.state.engine)
        yield c


def test_places_are_searched_by_name_code_and_level(client):
    found = client.get("/api/locations", params={"q": "sundar"}).json()
    assert {p["lgd_code"] for p in found} >= {VILLAGE, GP, BLOCK}
    assert [p["name"] for p in client.get("/api/locations", params={"q": "सुंदर"}).json()] == ["Sundarpur"]
    villages = client.get("/api/locations", params={"level": "village", "parent": GP}).json()
    assert [p["name"] for p in villages] == ["Kheda", "Sundarpur"]


def test_a_profile_needs_lokos_fields_and_a_village_lgd_code(client):
    created = client.post("/api/groups", json=SHG)
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["profile"]["approval_state"] == "draft" and body["missing"] == []
    assert [p["level"] for p in body["place"]] == ["state", "district", "block", "gram_panchayat", "village"]
    incomplete = client.post("/api/groups", json={**SHG, "promoted_by": None})
    assert incomplete.json()["error"]["code"] == "profile_incomplete"
    wrong_level = client.post("/api/groups", json={**SHG, "lgd_code": BLOCK})
    assert wrong_level.json()["error"]["code"] == "place_unknown"
    unknown = client.post("/api/groups", json={**SHG, "lgd_code": "123"})
    assert unknown.json()["error"]["code"] == "place_unknown"
    vo = client.post("/api/groups", json={"kind": "vo", "name": "Sundarpur VO", "formation_date": "2023-01-01",
                                          "promoted_by": "srlm", "address": "Panchayat bhawan", "lgd_code": GP})
    assert vo.status_code == 200, vo.text


def test_every_change_is_a_new_version_and_old_ones_stay(client, owner_engine):
    group = client.post("/api/groups", json=SHG).json()
    gid = group["id"]
    r = client.patch(f"/api/groups/{gid}", json={"address": "Ward 4, Sundarpur", "reason": "naya pata"})
    assert r.json()["version"] == 2
    client.patch(f"/api/groups/{gid}", json={"address": "Ward 4, Sundarpur"})        # no change, no version
    versions = client.get(f"/api/groups/{gid}/versions").json()
    assert [v["version"] for v in versions] == [1, 2]
    assert versions[0]["profile"]["address"] == "Ward 3, Sundarpur"
    assert versions[1]["profile"]["address"] == "Ward 4, Sundarpur" and versions[1]["reason"] == "naya pata"
    with owner_engine.begin() as conn, pytest.raises(DBAPIError):
        conn.execute(text("UPDATE group_version SET profile = '{}'"))


def test_submit_needs_a_bank_account_and_office_bearers_then_lokos_code_approves(client):
    bearers_of(client)                          # the demo group's office bearers
    demo = client.get("/api/group").json()["id"]
    client.patch(f"/api/groups/{demo}", json={k: v for k, v in SHG.items() if k not in ("kind", "name")})
    refused = client.post(f"/api/groups/{demo}/submit")
    assert refused.json()["error"]["code"] == "profile_incomplete"
    client.post(f"/api/groups/{demo}/bank-accounts", json={"bank_name": "State Bank of India", "branch": "Sundarpur",
                                                           "ifsc": "SBIN0001234", "number": "30012345678"})
    sent = client.post(f"/api/groups/{demo}/submit")
    assert sent.status_code == 200 and sent.json()["profile"]["approval_state"] == "uploaded"
    rejected = client.post(f"/api/groups/{demo}/rejection", json={"note": "Formation date galat"})
    assert rejected.json()["profile"]["approval_state"] == "rejected"
    client.post(f"/api/groups/{demo}/submit")
    approved = client.post(f"/api/groups/{demo}/lokos-code", json={"code": "SHG-0042", "on": "2026-12-01"})
    assert approved.json()["profile"]["approval_state"] == "approved"
    assert approved.json()["profile"]["lokos_code"] == "SHG-0042"


def test_a_lokos_code_is_unique_and_only_an_admin_changes_it(client):
    from datetime import date

    from app.core.database import SYSTEM, scoped_session
    from app.core.errors import ApiError
    from app.registry.models import Group
    from app.registry.shg_vo_clf import record_lokos_code

    vo = client.post("/api/groups", json={"kind": "vo", "name": "VO", "formation_date": "2023-01-01",
                                          "promoted_by": "srlm", "address": "GP", "lgd_code": GP}).json()["id"]
    early = client.post(f"/api/groups/{vo}/lokos-code", json={"code": "VO-1", "on": "2026-12-01"})
    assert early.json()["error"]["code"] == "not_uploaded"
    client.post(f"/api/groups/{vo}/bank-accounts", json={"bank_name": "SBI", "branch": "Sundarpur",
                                                         "ifsc": "SBIN0001234", "number": "300123456789"})
    assert client.post(f"/api/groups/{vo}/submit").status_code == 200
    assert client.post(f"/api/groups/{vo}/lokos-code", json={"code": "vo-1", "on": "2026-12-01"}).json()[
        "profile"]["lokos_code"] == "VO-1"
    demo = client.get("/api/group").json()
    taken = client.post(f"/api/groups/{demo['id']}/lokos-code", json={"code": "VO-1", "on": "2026-12-01"})
    assert taken.json()["error"]["code"] == "lokos_code_taken"
    member = client.post(f"/api/members/{demo['members'][0]['id']}/lokos-code", json={"code": "M1", "on": "2026-12-01"})
    assert member.json()["error"]["code"] == "group_not_approved"
    with scoped_session(client.app.state.engine, SYSTEM) as s:
        group = s.get(Group, vo)
        with pytest.raises(ApiError) as refused:
            record_lokos_code(s, group, "VO-2", date(2026, 12, 2), recorded_by="crp", admin=False)
        assert refused.value.code == "lokos_code_locked"
        record_lokos_code(s, group, "VO-2", date(2026, 12, 2), recorded_by="admin", admin=True)
        assert group.lokos_code == "VO-2"


def test_federation_links_shg_to_vo_and_vo_to_clf_only(client):
    shg = client.post("/api/groups", json=SHG).json()["id"]
    vo = client.post("/api/groups", json={"kind": "vo", "name": "VO", "formation_date": "2023-01-01",
                                          "promoted_by": "srlm", "address": "GP", "lgd_code": GP}).json()["id"]
    clf = client.post("/api/groups", json={"kind": "clf", "name": "CLF", "formation_date": "2022-01-01",
                                           "promoted_by": "srlm", "address": "Block", "lgd_code": BLOCK}).json()["id"]
    assert client.post(f"/api/groups/{shg}/parent", json={"parent_id": clf}).json()["error"]["code"] == "federation_kind"
    assert client.post(f"/api/groups/{shg}/parent", json={"parent_id": vo}).json()["profile"]["parent_id"] == vo
    assert client.post(f"/api/groups/{vo}/parent", json={"parent_id": clf}).json()["profile"]["parent_id"] == clf
    client.patch(f"/api/groups/{clf}", json={"status": "inactive"})
    other_vo = client.post("/api/groups", json={"kind": "vo", "name": "VO 2", "formation_date": "2023-01-01",
                                                "promoted_by": "srlm", "address": "GP", "lgd_code": GP}).json()["id"]
    assert client.post(f"/api/groups/{other_vo}/parent", json={"parent_id": clf}).json()["error"]["code"] == \
        "federation_inactive"


def test_the_app_still_runs_its_one_shg_when_vos_exist(client):
    name = client.get("/api/group").json()["name"]
    client.post("/api/groups", json={"kind": "vo", "name": "AAA VO", "formation_date": "2023-01-01",
                                     "promoted_by": "srlm", "address": "GP", "lgd_code": GP})
    assert client.get("/api/group").json()["name"] == name
