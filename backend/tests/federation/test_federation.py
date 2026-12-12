"""federation (step 9): a VO sees its SHGs in totals only, checks their seals, and lends CIF under its own
office bearers' signatures; an SHG asks for it and hears the answer; nobody else reaches any of it."""

from __future__ import annotations

import pytest

from app.core.database import SYSTEM, scoped_session
from app.identity.roles import grant_role, register_person
from app.ledger.accounts import BANK, GRANTS
from app.ledger.postings import credit, debit, post
from app.models import Group
from tests.authenticator import Authenticator
from tests.helpers import member_ids
from tests.identity.phones import Phone
from tests.identity.test_access import client, people  # noqa: F401  (the fixtures: real phones and roles)


class Vo:
    """A VO above the demo SHG, with three office bearers on their own phones and money in its bank."""

    def __init__(self, client, money: int = 100_000):
        self.client = client
        engine = client.app.state.engine
        with scoped_session(engine, SYSTEM) as s:
            shg = s.exec(Group.__table__.select().where(Group.kind == "shg")).first()
            vo = Group(name="Ujala Gram Sangathan", kind="vo")
            s.add(vo)
            s.flush()
            row = s.get(Group, shg.id)
            row.parent_id = vo.id
            s.add(row)
            self.person = {}
            for role, name in (("president", "Meera"), ("secretary", "Gauri"), ("treasurer", "Lata")):
                p = register_person(s, name)
                grant_role(s, p.id, vo.id, role, granted_by="test")
                self.person[role] = p.id
            post(s, vo.id, [debit(BANK, money), credit(GRANTS, money)], key="vo-opening", kind="opening",
                 created_by="test", narration="CIF from the mission")
            s.commit()
            self.id, self.shg = vo.id, shg.id
        self.passkey = {role: Authenticator() for role in self.person}
        self.headers = {}
        for role, pid in self.person.items():
            options = client.post(f"/api/people/{pid}/passkeys/options").json()
            done = client.post(f"/api/people/{pid}/passkeys", json={"credential": self.passkey[role].create(options)})
            assert done.status_code == 200, done.text
            phone = Phone()
            assert phone.bind(client, pid).status_code == 200
            self.headers[role] = {"Authorization": f"Bearer {phone.sign_in(client).json()['access_token']}"}

    def sign(self, proposal_id: str, role: str) -> dict:
        options = self.client.post(f"/api/proposals/{proposal_id}/signatures/options",
                                   json={"person_id": self.person[role]})
        assert options.status_code == 200, options.text
        r = self.client.post(f"/api/proposals/{proposal_id}/signatures",
                             json={"credential": self.passkey[role].get(options.json()), "decision": "approve"})
        assert r.status_code == 200, r.text
        return r.json()


@pytest.fixture
def vo(client):  # noqa: F811
    return Vo(client)


def test_the_vo_sees_its_shg_in_totals_with_no_member_named(client, vo, people):  # noqa: F811
    me = client.get("/api/me", headers=vo.headers["president"]).json()
    assert me["federations"] == [{"group_id": vo.id, "name": "Ujala Gram Sangathan", "kind": "vo",
                                  "roles": ["president"]}]
    assert client.get("/api/me", headers=people["headers"]["president"]).json()["federations"] == []
    r = client.get(f"/api/federation/{vo.id}/dashboard", headers=vo.headers["president"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["kind"] == "vo" and [g["group_id"] for g in body["groups"]] == [vo.shg]
    shg = body["groups"][0]
    assert shg["members"] > 0 and shg["savings"] >= 0 and body["totals"]["groups"] == 1
    assert body["line"]["speak"]
    for name in member_ids(client):                        # totals only: no member's name anywhere
        assert name not in r.text
    for alert in body["alerts"]:
        assert alert["group_name"] in alert["line"]["show"]
    # the SHG's own people are not the VO's: refused, or (the VO is invisible to them) not found
    for role in ("member", "president", "bookkeeper"):
        refused = client.get(f"/api/federation/{vo.id}/dashboard", headers=people["headers"][role])
        assert refused.status_code in (403, 404) and "groups" not in refused.json(), role
    # an SHG is not a federation
    assert client.get(f"/api/federation/{vo.shg}/dashboard").status_code == 404


def test_the_seal_inbox_checks_each_shgs_books(client, vo):
    r = client.get(f"/api/federation/{vo.id}/seals", headers=vo.headers["secretary"])
    assert r.status_code == 200, r.text
    (shg,) = r.json()["groups"]
    assert shg["group_id"] == vo.shg and shg["books_ok"] is True and shg["problem"] is None


def test_cif_is_asked_by_the_shg_lent_on_two_signatures_and_paid_back_after_haan(client, vo, people):  # noqa: F811
    shg_president = people["headers"]["president"]
    asked = client.post(f"/api/groups/{vo.shg}/cif", headers=shg_president,
                        json={"amount": 50_000, "period_months": 24, "purpose": "bakri palan"})
    assert asked.status_code == 200, asked.text
    cif = asked.json()["cif_id"]
    assert asked.json()["status"] == "requested" and asked.json()["vo_id"] == vo.id
    # a member of the SHG may not ask, and nobody in the SHG may decide
    assert client.post(f"/api/groups/{vo.shg}/cif", headers=people["headers"]["member"],
                       json={"amount": 1_000, "period_months": 6}).status_code == 403
    assert client.post(f"/api/federation/cif/{cif}/approve", headers=shg_president,
                       json={"rate_bp_per_year": 1200}).status_code in (403, 404)

    listed = client.get(f"/api/federation/{vo.id}/cif", headers=vo.headers["treasurer"]).json()["loans"]
    assert [x["cif_id"] for x in listed] == [cif]

    approved = client.post(f"/api/federation/cif/{cif}/approve", headers=vo.headers["treasurer"],
                           json={"rate_bp_per_year": 1200})
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "proposed"
    proposal = approved.json()["proposal_id"]
    again = client.post(f"/api/federation/cif/{cif}/approve", headers=vo.headers["treasurer"],
                        json={"rate_bp_per_year": 1200})
    assert again.status_code == 409
    asked_to_sign = client.get("/api/proposals/mine", headers=vo.headers["secretary"])
    assert asked_to_sign.status_code == 200, asked_to_sign.text
    assert [(i["proposal"]["id"], i["as"]) for i in asked_to_sign.json()] == [(proposal, "signer")]
    assert "CIF" in asked_to_sign.json()[0]["proposal"]["read_back"]["show"]
    vo.sign(proposal, "president")
    done = vo.sign(proposal, "secretary")
    assert done["status"] == "executed", done

    loans = client.get(f"/api/federation/{vo.id}/cif", headers=vo.headers["president"]).json()["loans"]
    assert (loans[0]["status"], loans[0]["outstanding"]) == ("active", 50_000)
    board = client.get(f"/api/federation/{vo.id}/dashboard", headers=vo.headers["president"]).json()
    assert board["groups"][0]["cif_outstanding"] == 50_000
    mine = client.get(f"/api/groups/{vo.shg}/cif", headers=shg_president).json()["loans"]
    assert mine[0]["status"] == "active" and "हाँ" in mine[0]["line"]["speak"]   # record it in your meeting

    too_much = client.post(f"/api/federation/cif/{cif}/payments", headers=vo.headers["treasurer"],
                           json={"principal": 60_000})
    assert too_much.status_code == 409
    paid = client.post(f"/api/federation/cif/{cif}/payments", headers=vo.headers["treasurer"],
                       json={"principal": 10_000, "interest": 500})
    assert paid.status_code == 200, paid.text
    assert paid.json()["status"] == "pending" and "सही है" in paid.json()["line"]["speak"]
    answer = client.post(f"/api/federation/cif-payments/{paid.json()['payment_id']}/answer",
                         headers=vo.headers["treasurer"], json={"said": "haan"})
    assert answer.status_code == 200, answer.text
    assert answer.json()["status"] == "posted"
    loans = client.get(f"/api/federation/{vo.id}/cif", headers=vo.headers["president"]).json()["loans"]
    assert loans[0]["outstanding"] == 40_000


def test_the_vo_says_no_with_a_reason_the_shg_hears(client, vo, people):  # noqa: F811
    cif = client.post(f"/api/groups/{vo.shg}/cif", headers=people["headers"]["president"],
                      json={"amount": 500_000, "period_months": 36}).json()["cif_id"]
    assert client.post(f"/api/federation/cif/{cif}/approve", headers=vo.headers["treasurer"],
                       json={"rate_bp_per_year": 1200}).status_code == 409          # more than the VO's bank holds
    assert client.post(f"/api/federation/cif/{cif}/decline", headers=vo.headers["treasurer"],
                       json={"reason": " "}).status_code == 422
    no = client.post(f"/api/federation/cif/{cif}/decline", headers=vo.headers["treasurer"],
                     json={"reason": "abhi kosh mein itna paisa nahin"})
    assert no.status_code == 200 and no.json()["status"] == "declined"
    heard = client.get(f"/api/groups/{vo.shg}/cif", headers=people["headers"]["member"]).json()["loans"]
    assert "abhi kosh mein itna paisa nahin" in heard[0]["line"]["show"]


def test_sakhi_answers_a_vo_from_its_groups_totals(client, vo, people):  # noqa: F811
    from tests.assistant.test_sakhi import Call, Script, _ask

    def answer(results):
        totals = results[0][1]["totals"]
        return [Call("answer", {"speak": f"{totals['groups']} समूह, बचत ₹{totals['savings']}।",
                                "show": f"{totals['groups']} samooh, bachat ₹{totals['savings']}."})]

    model = Script([Call("federation_overview", {})], answer)
    out = _ask(client, vo.headers["president"], "humare samoohon ka haal batao", model, places=["federation"])
    assert out["via"] == "gemini" and out["tools"] == ["federation_overview"]
    assert "federation_overview" in model.tools and "my_position" not in model.tools
    facts = model.seen[1][0][1]
    board = client.get(f"/api/federation/{vo.id}/dashboard", headers=vo.headers["president"]).json()
    assert [g["name"] for g in facts["groups"]] == [g["name"] for g in board["groups"]]
    for name in member_ids(client):                         # totals only, even to Gemini
        assert name not in str(facts)
    # an SHG's office bearer is offered no federation view of her own group
    model = Script([Call("federation_overview", {})],
                   [Call("answer", {"speak": "ठीक है।", "show": "Theek hai."})])
    _ask(client, people["headers"]["president"], "VO ka haal", model)
    assert model.seen[1][0][1] == {"error": "not_a_federation"}
