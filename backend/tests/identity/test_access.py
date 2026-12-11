"""Who may call which route (routes.access), with real phones and tokens: a member, a bookkeeper, an
office bearer and a CRP each call every /api route, and get "not allowed" exactly where their
role does not reach. A member reads her own balance, loans and requests, and nobody else's."""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from app.core.settings import Settings
from app.identity.roles import PERMISSIONS
from app.main import API_MODULES, create_app
from app.routes.access import ADMIN, OWN, RULES, SIGNED_IN, rule_key
from tests.helpers import start_meeting, OFFICE_BEARERS, bearers_of
from tests.identity.phones import Phone

NOBODY = "01JZZZZZZZZZZZZZZZZZZZZZZZ"           # a well-formed id no record has
FILL = {"day": "2026-01-01", "row": "1"}

# Routes whose rule lets a role in, but which then narrow it themselves; the role each still refuses.
ROUTE_NARROWS: dict[str, set[str]] = {
    "GET /devices": {"member"},                             # anyone's phones (no person_id): manage_people
    "POST /people/{person_id}/passkeys/options": {"member"},   # manage_people where the signer signs
}
# Checked in the route after its body is read, so an empty body says nothing: tested on its own below.
OWN_TEST = {"POST /groups", "POST /people/{person_id}/passkeys"}


@pytest.fixture
def client(fresh_db):
    with TestClient(create_app(Settings(database_url=fresh_db, dev_sign_in=True, seed_on_start=True))) as c:
        yield c


def _member_ids(client) -> dict[str, str]:
    return {m["name_roman"]: m["id"] for m in client.get("/api/group").json()["members"]}


def _person(client, name: str, role: str, member_id: str | None = None) -> str:
    person_id = client.post("/api/people", json={"name": name}).json()["id"]
    r = client.post(f"/api/people/{person_id}/roles", json={"role": role, "member_id": member_id})
    assert r.status_code == 200, r.text
    return person_id


def _signed_in(client, person_id: str) -> dict[str, str]:
    phone = Phone()
    assert phone.bind(client, person_id).status_code == 200
    tokens = phone.sign_in(client).json()
    return {"Authorization": f"Bearer {tokens['access_token']}"}


@pytest.fixture
def people(client):
    """The development user sets up the group; then each person signs in on her own phone."""
    bearers = bearers_of(client)
    ids = _member_ids(client)
    others = [n for n in ids if n not in OFFICE_BEARERS.values()]
    her, other = others[0], others[1]
    person = {
        "member": _person(client, her, "member", ids[her]),
        "bookkeeper": _person(client, "Lekhpal", "bookkeeper"),
        "crp": _person(client, "Asha", "crp"),
        "president": bearers.person["president"],
    }
    headers = {role: _signed_in(client, pid) for role, pid in person.items()}
    return {"headers": headers, "person": person, "her": ids[her], "other": ids[other]}


def _routes() -> list[tuple[str, str]]:
    return [(method, route.path) for module in API_MODULES for route in module.router.routes
            for method in sorted(route.methods)]


def test_every_route_has_exactly_one_rule():
    keys = [rule_key(m, p) for m, p in _routes()]
    assert len(keys) == len(set(keys))
    assert sorted(set(keys) - set(RULES)) == [], "routes with no rule (they would refuse everyone)"
    assert sorted(set(RULES) - set(keys)) == [], "rules for routes that no longer exist"


def _expected(key: str, roles: set[str], role: str) -> bool:
    rule = RULES[key]
    if rule.action in (ADMIN, OWN):     # OWN: only her own record, and NOBODY is no one's
        return False
    if role in ROUTE_NARROWS.get(key, set()):
        return False
    return rule.action == SIGNED_IN or bool(roles & PERMISSIONS[rule.action])


ROLES_HELD = {"member": {"member"}, "bookkeeper": {"bookkeeper"}, "crp": {"crp"}, "president": {"president"}}


@pytest.mark.parametrize("role", ["member", "bookkeeper", "crp", "president"])
def test_each_role_reaches_exactly_the_routes_its_role_allows(client, people, role):
    wrong = []
    for method, path in _routes():
        key = rule_key(method, path)
        if key in OWN_TEST:
            continue
        url = "/api" + re.sub(r"\{(\w+)\}", lambda m: FILL.get(m[1], NOBODY), path)
        body = {"json": {}} if method in ("POST", "PUT", "PATCH") else {}
        r = client.request(method, url, headers=people["headers"][role], **body)
        refused = r.status_code == 403 and r.json()["error"]["code"] == "not_allowed"
        if refused == _expected(key, ROLES_HELD[role], role):
            wrong.append(f"{key}: {r.status_code} {r.text[:80]}")
    assert wrong == [], f"{role}:\n" + "\n".join(wrong)


def test_a_member_sees_her_own_money_and_nobody_elses(client, people):
    mine, h = people["her"], people["headers"]["member"]
    for url in (f"/api/members/{mine}/balance", f"/api/ledger/positions/{mine}", f"/api/loans?member_id={mine}",
                f"/api/members/{mine}/profile", f"/api/members/{mine}/consents"):
        assert client.get(url, headers=h).status_code == 200, url
        other = client.get(url.replace(mine, people["other"]), headers=h)
        assert (other.status_code, other.json()["error"]["code"]) == (403, "not_allowed"), url
    assert client.get("/api/group", headers=h).status_code == 403          # every member's balance
    totals = client.get("/api/group/totals", headers=h)
    assert totals.status_code == 200
    assert set(totals.json()) == {"group_id", "name", "members", "savings", "loans_out", "earnings", "cash"}


def test_the_crp_manages_the_group_from_her_own_phone(client, people):
    """She joins as the CRP with her own phone, then opens the group's screens (Samooh sambhaliye):
    the group with its members, and a meeting's summary on the Ledger screen."""
    h = people["headers"]["crp"]
    group = client.get("/api/group", headers=h)
    assert group.status_code == 200, group.text
    assert len(group.json()["members"]) >= 3
    meeting = start_meeting(client)
    assert client.get(f"/api/meetings/{meeting['id']}/summary", headers=h).status_code == 200


def test_she_answers_her_own_loan_request_and_not_another_members(client, people):
    keeper = people["headers"]["bookkeeper"]

    def ask(member_id: str) -> str:
        r = client.post("/api/loans/requests", headers=keeper, json={
            "member_id": member_id, "amount": 2000, "period_months": 4, "purpose": "bakri"})
        assert r.status_code == 200, r.text
        return r.json()["request"]["id"]

    h = people["headers"]["member"]
    hers = client.post(f"/api/loans/requests/{ask(people['her'])}/answer", headers=h, json={"said": "haan"})
    assert hers.status_code == 200 and hers.json()["status"] == "requested"
    theirs = client.post(f"/api/loans/requests/{ask(people['other'])}/answer", headers=h, json={"said": "haan"})
    assert (theirs.status_code, theirs.json()["error"]["code"]) == (403, "not_allowed")
    assert client.post("/api/loans/requests", headers=h, json={
        "member_id": people["her"], "amount": 2000, "period_months": 4, "purpose": "bakri"}).status_code == 403


def test_she_asks_for_her_own_loan_from_her_phone_and_not_for_another(client, people):
    """Mera loan, Loan maangiye: the draft is read back to her, her "haan" makes it a request, and
    the group decides in its meeting."""
    h = people["headers"]["member"]
    body = {"amount": 3000, "period_months": 6, "purpose": "silai machine"}
    asked = client.post(f"/api/members/{people['her']}/loan-requests", headers=h, json=body)
    assert asked.status_code == 200, asked.text
    assert asked.json()["line"]["speak"] and asked.json()["request"]["status"] == "draft"
    said = client.post(f"/api/loans/requests/{asked.json()['request']['id']}/answer", headers=h, json={"said": "haan"})
    assert said.json()["status"] == "requested"
    listed = client.get("/api/loans/requests", headers=people["headers"]["bookkeeper"]).json()
    assert asked.json()["request"]["id"] in [r["id"] for r in listed]
    other = client.post(f"/api/members/{people['other']}/loan-requests", headers=h, json=body)
    assert (other.status_code, other.json()["error"]["code"]) == (403, "not_allowed")


def test_only_a_crp_or_bookkeeper_creates_a_group_profile(client, people):
    for role, refused in (("member", True), ("president", True), ("crp", False), ("bookkeeper", False)):
        r = client.post("/api/groups", headers=people["headers"][role], json={"kind": "vo", "name": f"VO {role}"})
        assert (r.status_code == 403) == refused, (role, r.text)      # allowed: then the profile's own checks


def test_only_those_who_manage_people_add_a_signers_passkey(client, people):
    signer = people["person"]["president"]
    for role, refused in (("member", True), ("bookkeeper", False), ("crp", False)):
        r = client.post(f"/api/people/{signer}/passkeys", headers=people["headers"][role], json={"credential": {}})
        assert (r.status_code == 403) == refused, (role, r.text)      # allowed: then the passkey's own checks


def test_me_says_who_is_signed_in(client, people):
    me = client.get("/api/me", headers=people["headers"]["member"]).json()
    assert (me["person_id"], me["member_id"], me["roles"], me["admin"]) == (
        people["person"]["member"], people["her"], ["member"], False)
    assert me["device"]["kind"] == "personal" and me["group_id"]
    keeper = client.get("/api/me", headers=people["headers"]["bookkeeper"]).json()
    assert (keeper["roles"], keeper["member_id"]) == (["bookkeeper"], None)
    dev = client.get("/api/me").json()
    assert (dev["admin"], dev["device"]) == (True, None)


def test_only_the_local_development_user_resets_or_rebuilds(client, people):
    for role, h in people["headers"].items():
        for method, url in (("POST", "/api/demo/reset"), ("GET", "/api/ledger/rebuild"),
                            ("POST", "/api/ledger/fingerprints/2026-01-01")):
            assert client.request(method, url, headers=h).status_code == 403, (role, url)
    assert client.get("/api/ledger/rebuild").status_code == 200
