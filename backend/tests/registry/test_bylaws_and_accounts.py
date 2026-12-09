"""set_bylaws, bylaws_on, add_bank_account and set_primary_account, through the API."""

import base64
import secrets
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.settings import Settings
from app.main import create_app

KEY = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode()
TODAY = date.today()


@pytest.fixture
def client(fresh_db):
    app = create_app(Settings(database_url=fresh_db, dev_sign_in=True, field_encryption_key=KEY))
    with TestClient(app) as c:
        c.post("/api/demo/reset", json={"with_demo": True})
        yield c


def gid(client) -> str:
    return client.get("/api/group").json()["id"]


def test_a_new_version_starts_on_its_date_and_the_old_one_stays(client):
    g = gid(client)
    later = (TODAY + timedelta(days=10)).isoformat()
    r = client.post(f"/api/groups/{g}/bylaws", json={"rules": {"compulsory_savings": 200,
                                                               "loan_interest_percent_per_month": 2,
                                                               "meeting_frequency": "monthly", "meeting_day": "10"},
                                                     "effective_from": later, "resolution": "Aam sabha ka faisla"})
    assert r.status_code == 200 and r.json()["version"] == 2
    assert client.get(f"/api/groups/{g}/bylaws/on", params={"day": TODAY.isoformat()}).json()["rules"][
        "compulsory_savings"] == 100
    assert client.get(f"/api/groups/{g}/bylaws/on", params={"day": later}).json()["rules"]["compulsory_savings"] == 200
    assert [v["version"] for v in client.get(f"/api/groups/{g}/bylaws").json()] == [1, 2]
    assert client.get("/api/group").json()["savings_per_meeting"] == 100       # today's rules, not tomorrow's
    earlier = client.post(f"/api/groups/{g}/bylaws", json={"rules": {}, "effective_from": TODAY.isoformat(),
                                                           "resolution": "x"})
    assert earlier.json()["error"]["code"] == "bylaws_backdated"


def test_calculations_read_the_rules_in_force(client):
    g = gid(client)
    sunita = next(m for m in client.get("/api/group").json()["members"] if m["name_roman"] == "Sunita")
    assert sunita["interest_due"] == 50                    # 1% a month on 5,000
    client.post(f"/api/groups/{g}/bylaws", json={"rules": {"loan_interest_percent_per_month": 2},
                                                 "effective_from": TODAY.isoformat(), "resolution": "Byaaj badha"})
    sunita = next(m for m in client.get("/api/group").json()["members"] if m["name_roman"] == "Sunita")
    assert sunita["interest_due"] == 100


@pytest.mark.parametrize("rules,code", [({"meeting_frequency": "daily"}, "bylaws_frequency"),
                                        ({"meeting_frequency": "weekly", "meeting_day": "15"}, "bylaws_meeting_day"),
                                        ({"compulsory_savings": 100.5}, "bylaws_whole_rupees"),
                                        ({"compulsory_savings": -5}, "bylaws_whole_rupees"),
                                        ({"loan_interest_percent_per_month": 24}, "bylaws_rate"),
                                        ({"share_out": "lottery"}, "bylaws_unknown"),
                                        ({"anything": 1}, "bylaws_unknown")])
def test_bad_rules_are_refused(client, rules, code):
    r = client.post(f"/api/groups/{gid(client)}/bylaws", json={"rules": rules, "effective_from": TODAY.isoformat(),
                                                                "resolution": "x"})
    assert (r.status_code, r.json()["error"]["code"]) == (422, code)


def test_bylaws_are_append_only(client, owner_engine):
    with owner_engine.begin() as conn, pytest.raises(DBAPIError):
        conn.execute(text("UPDATE bylaws SET rules = '{}'"))


def test_account_numbers_are_encrypted_and_masked(client, owner_engine):
    g = gid(client)
    body = {"bank_name": "State Bank of India", "branch": "Sundarpur", "ifsc": "sbin0001234", "number": "3001 2345 6789"}
    first = client.post(f"/api/groups/{g}/bank-accounts", json=body).json()
    assert first["masked_number"] == "XXXX6789" and first["is_primary"] is True and first["ifsc"] == "SBIN0001234"
    with owner_engine.connect() as conn:
        stored = conn.execute(text("SELECT number_sealed FROM bank_account")).scalar()
    assert "300123456789" not in stored and stored.startswith("v1.")
    assert client.post(f"/api/groups/{g}/bank-accounts", json=body).json()["error"]["code"] == "account_known"
    second = client.post(f"/api/groups/{g}/bank-accounts", json={**body, "number": "999988887777"}).json()
    assert second["is_primary"] is False
    client.post(f"/api/bank-accounts/{second['id']}/primary")
    accounts = {a["id"]: a["is_primary"] for a in client.get(f"/api/groups/{g}/bank-accounts").json()}
    assert accounts == {first["id"]: False, second["id"]: True}
    assert "300123456789" not in str(client.get(f"/api/groups/{g}/bank-accounts").json())


@pytest.mark.parametrize("field,value,code", [("ifsc", "SBIN1234567", "ifsc_bad"), ("number", "12AB45678", "account_number_bad"),
                                              ("number", "12345678", "invalid_request")])
def test_bad_accounts_are_refused(client, field, value, code):
    body = {"bank_name": "SBI", "branch": "X", "ifsc": "SBIN0001234", "number": "300123456789", field: value}
    assert client.post(f"/api/groups/{gid(client)}/bank-accounts", json=body).json()["error"]["code"] == code


def test_without_the_field_key_an_account_says_key_not_set(fresh_db):
    with TestClient(create_app(Settings(database_url=fresh_db, dev_sign_in=True))) as c:
        c.post("/api/demo/reset", json={"with_demo": True})
        r = c.post(f"/api/groups/{gid(c)}/bank-accounts", json={"bank_name": "SBI", "branch": "X",
                                                                "ifsc": "SBIN0001234", "number": "300123456789"})
        assert (r.status_code, r.json()["error"]["code"]) == (503, "key_not_set")
