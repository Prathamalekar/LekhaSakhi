"""federation, the rest: a member sends her own dispute to her VO, which advises; a CIF loan's monthly
instalments and what is late; each SHG's grade on the VO's dashboard."""

from __future__ import annotations

from datetime import timedelta

from app.core.database import SYSTEM, scoped_session
from app.core.time import today
from app.federation.models import CifLoan
from tests.federation.test_federation import vo  # noqa: F401  (the fixture: a VO above the demo SHG)
from tests.identity.test_access import client, people  # noqa: F401


def _her_dispute(client, people) -> str:  # noqa: F811
    r = client.post(f"/api/members/{people['her']}/disputes", headers=people["headers"]["member"],
                    json={"said": "meri bachat kam likhi hai"})
    assert r.status_code == 200, r.text
    return r.json()["dispute"]["id"]


def test_she_sends_her_dispute_to_the_vo_which_advises(client, vo, people):  # noqa: F811
    dispute = _her_dispute(client, people)
    # only she: her words go with it, not even her president may send them
    for role in ("president", "bookkeeper"):
        refused = client.post(f"/api/disputes/{dispute}/escalate", headers=people["headers"][role],
                              json={"said": "samooh nahin sun raha"})
        assert refused.status_code == 403, role
    assert client.post(f"/api/disputes/{dispute}/escalate", headers=people["headers"]["member"],
                       json={"said": "  "}).status_code == 422
    sent = client.post(f"/api/disputes/{dispute}/escalate", headers=people["headers"]["member"],
                       json={"said": "samooh nahin sun raha"})
    assert sent.status_code == 200, sent.text
    assert sent.json()["dispute"]["escalated_to"] == vo.id and sent.json()["line"]["speak"]
    again = client.post(f"/api/disputes/{dispute}/escalate", headers=people["headers"]["member"],
                        json={"said": "phir se"})
    assert again.status_code == 409

    # the VO sees it, with her words, and nobody in the SHG reads the VO's list
    listed = client.get(f"/api/federation/{vo.id}/disputes", headers=vo.headers["secretary"])
    assert listed.status_code == 200, listed.text
    (row,) = listed.json()
    assert (row["dispute_id"], row["shg_id"], row["escalation_said"]) == (dispute, vo.shg, "samooh nahin sun raha")
    assert row["vo_advice"] == "" and row["days_waiting"] == 0
    assert client.get(f"/api/federation/{vo.id}/disputes",
                      headers=people["headers"]["president"]).status_code in (403, 404)
    board = client.get(f"/api/federation/{vo.id}/dashboard", headers=vo.headers["president"]).json()
    assert board["groups"][0]["disputes_waiting"] == 1
    assert "disputes" in {a["rule"] for a in board["alerts"]}

    advised = client.post(f"/api/federation/{vo.id}/disputes/{dispute}/advice", headers=vo.headers["president"],
                          json={"said": "agli baithak mein passbook se milaiye"})
    assert advised.status_code == 200, advised.text
    assert advised.json()["dispute"]["vo_advice"] == "agli baithak mein passbook se milaiye"
    assert advised.json()["line"]["speak"]
    # she hears the advice on her own dispute; the SHG still settles it in its meeting
    mine = client.get("/api/disputes", params={"member_id": people["her"]}, headers=people["headers"]["member"])
    assert mine.status_code == 200, mine.text
    assert {d["id"]: d["vo_advice"] for d in mine.json()}[dispute] == "agli baithak mein passbook se milaiye"
    assert {d["id"]: d["status"] for d in mine.json()}[dispute] == "open"
    # the SHG's people may not advise for the VO, and a VO advises only on what was sent to it
    assert client.post(f"/api/federation/{vo.id}/disputes/{dispute}/advice", headers=people["headers"]["president"],
                       json={"said": "x"}).status_code in (403, 404)
    other = _her_dispute(client, people)
    assert client.post(f"/api/federation/{vo.id}/disputes/{other}/advice", headers=vo.headers["president"],
                       json={"said": "x"}).status_code == 404


def test_a_group_with_no_vo_keeps_its_disputes_at_home(client, people):  # noqa: F811
    dispute = _her_dispute(client, people)
    r = client.post(f"/api/disputes/{dispute}/escalate", headers=people["headers"]["member"],
                    json={"said": "samooh nahin sun raha"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "no_vo"


def _active_cif(client, vo, people) -> str:  # noqa: F811
    cif = client.post(f"/api/groups/{vo.shg}/cif", headers=people["headers"]["president"],
                      json={"amount": 12_000, "period_months": 12}).json()["cif_id"]
    proposal = client.post(f"/api/federation/cif/{cif}/approve", headers=vo.headers["treasurer"],
                           json={"rate_bp_per_year": 1200}).json()["proposal_id"]
    vo.sign(proposal, "president")
    assert vo.sign(proposal, "secretary")["status"] == "executed"
    return cif


def test_a_cif_loan_has_monthly_instalments_and_what_is_late_is_said(client, vo, people):  # noqa: F811
    cif = _active_cif(client, vo, people)
    fresh = client.get(f"/api/federation/cif/{cif}/schedule", headers=vo.headers["treasurer"])
    assert fresh.status_code == 200, fresh.text
    body = fresh.json()
    assert len(body["instalments"]) == 12 and sum(i["principal"] for i in body["instalments"]) == 12_000
    assert body["late"] == 0 and {i["status"] for i in body["instalments"]} == {"due"}
    assert body["instalments"][0]["interest"] == 120          # 12% a year on 12,000 for a month

    # two months on, with nothing paid: the first instalment is late
    with scoped_session(client.app.state.engine, SYSTEM) as s:
        row = s.get(CifLoan, cif)
        row.disbursed_on = today() - timedelta(days=70)
        s.add(row)
        s.commit()
    late = client.get(f"/api/federation/cif/{cif}/schedule", headers=vo.headers["treasurer"]).json()
    first, second = late["instalments"][:2]
    assert first["status"] == "late" and second["status"] == "late" and late["late"] == first["total"] + second["total"]
    assert late["days_late"] > 30 and late["line"]["speak"]
    board = client.get(f"/api/federation/{vo.id}/dashboard", headers=vo.headers["president"]).json()
    assert board["groups"][0]["cif_late"] == late["late"]
    assert "cif_overdue" in {a["rule"] for a in board["alerts"]}
    loans = client.get(f"/api/federation/{vo.id}/cif", headers=vo.headers["president"]).json()["loans"]
    assert loans[0]["late"] == late["late"] and loans[0]["next_due"] == first["total"]

    # a payment covers the oldest instalment first
    paid = client.post(f"/api/federation/cif/{cif}/payments", headers=vo.headers["treasurer"],
                       json={"principal": first["principal"], "interest": first["interest"]}).json()
    client.post(f"/api/federation/cif-payments/{paid['payment_id']}/answer", headers=vo.headers["treasurer"],
                json={"said": "haan"})
    after = client.get(f"/api/federation/cif/{cif}/schedule", headers=vo.headers["treasurer"]).json()
    assert [i["status"] for i in after["instalments"][:3]] == ["paid", "late", "due"]
    assert after["late"] == second["total"]
    # the SHG hears its own dues; the SHG's members may not read the VO's schedule
    mine = client.get(f"/api/groups/{vo.shg}/cif", headers=people["headers"]["president"]).json()["loans"]
    assert mine[0]["late"] == second["total"]
    assert client.get(f"/api/federation/cif/{cif}/schedule",
                      headers=people["headers"]["member"]).status_code in (403, 404)


def test_a_requested_cif_has_no_schedule_yet(client, vo, people):  # noqa: F811
    cif = client.post(f"/api/groups/{vo.shg}/cif", headers=people["headers"]["president"],
                      json={"amount": 5_000, "period_months": 6}).json()["cif_id"]
    r = client.get(f"/api/federation/cif/{cif}/schedule", headers=vo.headers["treasurer"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "cif_not_active"


def test_the_dashboard_grades_each_shg(client, vo):
    board = client.get(f"/api/federation/{vo.id}/dashboard", headers=vo.headers["president"]).json()
    shg = board["groups"][0]
    assert shg["grade"] in ("A", "B", "C") and 0 <= shg["grade_points"] <= 100
