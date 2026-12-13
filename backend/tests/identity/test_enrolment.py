"""S4: enrolment codes bind a new phone without a token, and passkeys made through Android's
Credential Manager (origin android:apk-key-hash:...) verify once the app's certificate is set."""

import base64
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app.core.settings import Settings, android_fingerprints, android_origin
from app.core.time import now
from app.identity import enrolment as enrolment_module
from app.main import create_app
from tests.authenticator import Authenticator
from tests.helpers import bearers_of
from tests.identity.phones import Phone

FINGERPRINT = ":".join(["AB"] * 32)


@pytest.fixture
def client(fresh_db):
    app = create_app(Settings(database_url=fresh_db, dev_sign_in=True))
    with TestClient(app) as c:
        c.post("/api/demo/reset", json={"with_demo": True})
        c.db_url = fresh_db
        yield c


def bearer(tokens: dict) -> dict:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def code_for(client, person_id: str, kind: str = "personal", headers: dict | None = None) -> dict:
    r = client.post("/api/enrolments", json={"person_id": person_id, "kind": kind}, headers=headers or {})
    assert r.status_code == 200, r.text
    return r.json()


def redeem(client, phone: Phone, code: str, kind: str = "personal"):
    r = client.post("/api/enrolments/redeem", json={"code": code, "public_key": phone.public_key,
                                                    "app_version": "1.0.0", "kind": kind})
    if r.status_code == 200:
        phone.device_id = r.json()["id"]
    return r


def error(r) -> tuple[int, str]:
    return r.status_code, r.json()["error"]["code"]


def sql(client, statement: str, **values):
    engine = create_engine(client.db_url)
    with engine.begin() as connection:
        result = connection.execute(text(statement), values)
        rows = result.fetchall() if result.returns_rows else []
    engine.dispose()
    return rows


def test_a_code_binds_her_new_phone_once_and_she_signs_in(client):
    people = bearers_of(client).person
    made = code_for(client, people["secretary"])
    assert len(made["code"]) == 8 and made["code"].isdigit() and made["kind"] == "personal"
    assert made["expires_at"] > now().isoformat()

    phone = Phone()
    r = redeem(client, phone, made["code"])
    assert r.status_code == 200, r.text
    assert r.json()["person_id"] == people["secretary"] and r.json()["kind"] == "personal"
    tokens = phone.sign_in(client)
    assert tokens.status_code == 200 and tokens.json()["person_id"] == people["secretary"]

    assert error(redeem(client, Phone(), made["code"])) == (409, "enrolment_used")
    # Only the hash is kept, and each step left its audit row.
    stored = sql(client, "SELECT code_hash, used_at, device_id FROM enrolment")
    assert len(stored) == 1 and made["code"] not in stored[0][0] and stored[0][2] == phone.device_id
    kinds = {k for (k,) in sql(client, "SELECT kind FROM audit_log WHERE kind LIKE 'enrolment%' OR kind = 'device_bound'")}
    assert kinds == {"enrolment_made", "enrolment_refused", "device_bound"}


def test_a_signed_in_crp_makes_a_code_and_a_plain_member_cannot(client):
    people = bearers_of(client).person
    crp = client.post("/api/people", json={"name": "Asha"}).json()["id"]
    client.post(f"/api/people/{crp}/roles", json={"role": "crp", "resolution": "Block ne bheja"})
    crp_phone = Phone()
    crp_phone.bind(client, crp)
    crp_tokens = crp_phone.sign_in(client).json()
    made = code_for(client, people["treasurer"], headers=bearer(crp_tokens))
    assert redeem(client, Phone(), made["code"]).status_code == 200

    member = client.post("/api/people", json={"name": "Geeta"}).json()["id"]
    client.post(f"/api/people/{member}/roles", json={"role": "member", "resolution": "Sadasya"})
    member_phone = Phone()
    member_phone.bind(client, member)
    refused = client.post("/api/enrolments", json={"person_id": member, "kind": "personal"},
                          headers=bearer(member_phone.sign_in(client).json()))
    assert refused.status_code == 403


def test_five_wrong_tries_close_every_open_code(client):
    people = bearers_of(client).person
    made = code_for(client, people["president"])
    wrong = "00000000" if made["code"] != "00000000" else "11111111"
    for _ in range(enrolment_module.MAX_TRIES):
        assert error(redeem(client, Phone(), wrong)) == (401, "enrolment_code_wrong")
    assert error(redeem(client, Phone(), made["code"])) == (403, "enrolment_locked")
    # A new code is open again; the dead one's tries stay where they were.
    fresh = code_for(client, people["president"])
    assert redeem(client, Phone(), fresh["code"]).status_code == 200
    assert sorted(t for (t,) in sql(client, "SELECT tries FROM enrolment")) == [0, enrolment_module.MAX_TRIES]


def test_an_old_code_and_a_code_for_another_kind_are_refused_and_left_as_they_were(client):
    people = bearers_of(client).person
    old = code_for(client, people["president"])
    sql(client, "UPDATE enrolment SET expires_at = :at", at=now() - timedelta(seconds=1))
    assert error(redeem(client, Phone(), old["code"])) == (410, "enrolment_expired")

    group_code = code_for(client, people["president"], kind="group_phone")
    assert error(redeem(client, Phone(), group_code["code"], "personal")) == (422, "enrolment_kind_mismatch")
    phone = Phone()
    r = redeem(client, phone, group_code["code"], "group_phone")
    assert r.status_code == 200, r.text
    assert r.json()["kind"] == "group_phone" and r.json()["group_id"] is not None


def test_a_phone_already_bound_cannot_take_a_code_and_the_code_stays_open(client):
    people = bearers_of(client).person
    phone = Phone()
    assert phone.bind(client, people["president"]).status_code == 200
    made = code_for(client, people["secretary"])
    assert error(redeem(client, phone, made["code"])) == (409, "device_known")
    assert redeem(client, Phone(), made["code"]).status_code == 200


def test_her_own_device_that_lost_its_binding_finds_itself_again_with_a_fresh_code(client):
    people = bearers_of(client).person
    browser = Phone()
    assert browser.bind(client, people["president"]).status_code == 200
    first = browser.device_id
    made = code_for(client, people["president"])
    r = redeem(client, browser, made["code"])
    assert r.status_code == 200, r.text
    assert r.json()["id"] == first                              # the same device, not a second one
    assert browser.sign_in(client).status_code == 200
    assert sql(client, "SELECT count(*) FROM device WHERE person_id = :p", p=people["president"])[0][0] == 1
    assert error(redeem(client, browser, made["code"])) == (409, "enrolment_used")
    # A group phone's code never takes her own device's key.
    group_code = code_for(client, people["president"], kind="group_phone")
    assert error(redeem(client, browser, group_code["code"], "group_phone")) == (409, "device_known")


def test_the_operator_command_makes_the_first_person_and_her_code(client, monkeypatch, capsys):
    monkeypatch.setattr("app.core.settings.get_settings", lambda: Settings(database_url=client.db_url))
    enrolment_module.main(["--name", "Asha Devi"])
    printed = dict(line.split(" ", 1) for line in capsys.readouterr().out.splitlines())
    code = printed["code"].split(" ", 1)[0]
    phone = Phone()
    r = redeem(client, phone, code)
    assert r.status_code == 200, r.text
    assert r.json()["person_id"] == printed["person"] and r.json()["group_id"] is None
    assert phone.sign_in(client).status_code == 200


def test_the_operator_command_can_make_the_first_shg_with_her_as_its_crp(fresh_db, monkeypatch, capsys):
    with TestClient(create_app(Settings(database_url=fresh_db))) as c:       # a new server: no sign-in for anyone
        monkeypatch.setattr("app.core.settings.get_settings", lambda: Settings(database_url=fresh_db))
        enrolment_module.main(["--name", "Asha Devi", "--group-name", "Jai Maa Durga SHG"])
        printed = dict(line.split(" ", 1) for line in capsys.readouterr().out.splitlines())
        phone = Phone()
        assert redeem(c, phone, printed["code"].split(" ", 1)[0]).json()["person_id"] == printed["person"]
        tokens = phone.sign_in(c).json()
        me = c.get("/api/me", headers=bearer(tokens)).json()
        assert me["group_id"] == printed["group"] and me["roles"] == ["crp"]
        made = c.post("/api/enrolments", json={"person_id": printed["person"], "kind": "group_phone"},
                      headers=bearer(tokens))
        assert made.status_code == 200, made.text


def test_her_draft_group_gets_its_rules_from_setup_on_her_own_phone(fresh_db, monkeypatch, capsys):
    """The operator's group has no rules yet: loading it says so (the app shows Setup), and Setup,
    sent by the CRP from her own phone, gives it its first rules and its new name."""
    with TestClient(create_app(Settings(database_url=fresh_db))) as c:
        monkeypatch.setattr("app.core.settings.get_settings", lambda: Settings(database_url=fresh_db))
        enrolment_module.main(["--name", "Asha Devi", "--group-name", "Test Samooh"])
        printed = dict(line.split(" ", 1) for line in capsys.readouterr().out.splitlines())
        phone = Phone()
        redeem(c, phone, printed["code"].split(" ", 1)[0])
        h = bearer(phone.sign_in(c).json())
        assert error(c.get("/api/group", headers=h)) == (409, "no_bylaws")
        made = c.post("/api/group", headers=h, json={"name": "Jai Maa Durga SHG", "savings_per_meeting": 100,
                                                     "interest_rate_percent_per_month": 1, "meeting_frequency": "monthly",
                                                     "opening_earnings": 0})
        assert made.status_code == 200, made.text
        group = c.get("/api/group", headers=h).json()
        assert (group["id"], group["name"], group["savings_per_meeting"]) == (printed["group"], "Jai Maa Durga SHG", 100)


def test_android_fingerprints_become_origins_and_bad_ones_stop_the_app():
    assert android_fingerprints("ab" * 32 + ", ") == (FINGERPRINT,)
    digest = base64.urlsafe_b64encode(bytes([0xAB] * 32)).decode().rstrip("=")
    assert android_origin(FINGERPRINT) == "android:apk-key-hash:" + digest
    with pytest.raises(ValueError):
        android_fingerprints("AB:CD")
    settings = Settings(android_cert_fingerprints=(FINGERPRINT,))
    assert settings.passkey_origins()[-1] == android_origin(FINGERPRINT)


def _register(client, origin: str):
    person = client.post("/api/people", json={"name": "Asha"}).json()["id"]
    client.post(f"/api/people/{person}/roles", json={"role": "crp", "resolution": "Block ne bheja"})
    options = client.post(f"/api/people/{person}/passkeys/options").json()
    return client.post(f"/api/people/{person}/passkeys",
                       json={"credential": Authenticator(origin=origin).create(options)})


@pytest.mark.parametrize("linked", [True, False])
def test_a_passkey_from_the_android_app_counts_only_when_its_certificate_is_set(fresh_db, linked):
    settings = Settings(database_url=fresh_db, dev_sign_in=True,
                        android_cert_fingerprints=(FINGERPRINT,) if linked else ())
    with TestClient(create_app(settings)) as c:
        c.post("/api/demo/reset", json={"with_demo": True})
        r = _register(c, android_origin(FINGERPRINT))
        assert (r.status_code == 200) is linked, r.text
        links = c.get("/.well-known/assetlinks.json")
        assert links.status_code == 200 and links.headers["content-type"].startswith("application/json")
        if linked:
            [statement] = links.json()
            assert "delegate_permission/common.get_login_creds" in statement["relation"]
            assert statement["target"] == {"namespace": "android_app", "package_name": "in.onera.lekhasakhi",
                                           "sha256_cert_fingerprints": [FINGERPRINT]}
        else:
            assert links.json() == []
