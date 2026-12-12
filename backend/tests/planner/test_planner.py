"""planner and livelihoods (step 7): goals read back and kept after "haan", her diary hers alone, the
scheme files and her matches, the group's readiness; and the pure rules underneath."""

from __future__ import annotations

from datetime import date

import pytest

from app.models import Member
from app.planner.goals import _with_interest
from app.planner.schemes import all_schemes, explain_sip, match_schemes, per_period, premium_calendar
from tests.identity.test_access import client, people  # noqa: F401  (the fixtures: real phones and roles)


# ---- the pure rules ---------------------------------------------------------------------------

def test_every_scheme_file_has_the_documented_shape_and_waits_for_a_person_to_check_it():
    schemes = all_schemes()
    assert set(schemes) == {"pmjjby", "pmsby", "apy", "ssy", "ppf", "rd"}
    for s in schemes.values():
        assert s.source.startswith("https://") and s.name_hi
        assert s.amount is not None or s.chart
    assert schemes["pmjjby"].amount == 436 and schemes["pmsby"].amount == 20
    assert schemes["apy"].chart[1000][18] == 42 and schemes["apy"].chart[5000][40] == 1454


def _member(**kw) -> Member:
    return Member(group_id="g", name_roman="Asha", name_devanagari="आशा", **kw)


def test_schemes_match_her_age_and_say_unknown_when_she_has_not_shared_it():
    day = date(2026, 12, 12)
    young = {m.scheme.id: m for m in match_schemes(_member(date_of_birth=date(1996, 5, 1)), day)}
    assert young["apy"].status == "may" and young["apy"].monthly == {1000: 116, 5000: 577}   # 30 on the day
    assert young["ssy"].status == "unknown"                                                 # no word of a daughter
    older = {m.scheme.id for m in match_schemes(_member(age_years=55), day, daughter_under_10=False)}
    assert "pmjjby" not in older and "apy" not in older and "ssy" not in older and "pmsby" in older
    unknown = {m.scheme.id: m.status for m in match_schemes(_member(), day)}
    assert unknown["pmjjby"] == "unknown"
    joined = {m.scheme.id: m.status for m in match_schemes(_member(age_years=30, insurance_type="PMJJBY"), day)}
    assert joined["pmjjby"] == "joined"


def test_the_premium_calendar_puts_the_insurance_before_the_first_of_june():
    due = premium_calendar([("pmsby", None), ("apy", 106)], date(2026, 12, 12))
    assert (due[0].scheme, due[0].on, due[0].amount) == ("pmsby", date(2027, 5, 31), 20)
    assert (due[1].scheme, due[1].on, due[1].amount, due[1].every) == ("apy", None, 106, "month")


def test_an_sip_is_a_range_that_never_overstates():
    out = explain_sip(500, 10)
    assert out["paid_in"] == 60_000 and out["low"] < out["high"]
    assert 80_000 < out["low"] < 84_000 and 112_000 < out["high"] < 117_000
    with pytest.raises(Exception):
        explain_sip(0, 10)


def test_amounts_per_meeting_round_up_and_interest_only_lowers_them():
    assert per_period(50_000, 60) == 834 and per_period(0, 5) == 0
    assert _with_interest(50_000, 60, 1, 0) == 834
    assert _with_interest(50_000, 60, 1, 6) < 834


# ---- goals, from her own phone ----------------------------------------------------------------

def test_a_goal_is_read_back_kept_after_haan_and_hers_alone(client, people):  # noqa: F811
    h, mine = people["headers"]["member"], people["her"]
    asked = client.post(f"/api/members/{mine}/goals", headers=h, json={
        "kind": "education", "amount": 50_000, "target_date": "2031-12-01", "title": "beti ki padhai"})
    assert asked.status_code == 200, asked.text
    assert "हाँ" in asked.json()["line"]["speak"] and asked.json()["status"] == "draft"
    # five years away: she hears the year too, not just "एक दिसंबर"
    assert "दो हज़ार इकतीस" in asked.json()["line"]["speak"] and "1 Dec 2031" in asked.json()["line"]["show"]
    assert client.get(f"/api/members/{mine}/goals", headers=h).json()["goals"] == []      # not yet
    unclear = client.post(f"/api/planner/goals/{asked.json()['goal_id']}/answer", headers=h, json={"text": "pata nahi"})
    assert unclear.json()["result"] == "unclear"
    kept = client.post(f"/api/planner/goals/{asked.json()['goal_id']}/answer", headers=h, json={"text": "haan"})
    assert kept.json()["result"] == "kept"
    goals = client.get(f"/api/members/{mine}/goals", headers=h).json()["goals"]
    assert [g["amount"] for g in goals] == [50_000] and goals[0]["per_meeting"] > 0
    for role in ("bookkeeper", "president", "crp"):          # her goals are hers: no role reads them
        r = client.get(f"/api/members/{mine}/goals", headers=people["headers"][role])
        assert (r.status_code, r.json()["error"]["code"]) == (403, "not_allowed"), role
    other = client.post(f"/api/members/{people['other']}/goals", headers=h, json={
        "kind": "house", "amount": 1000, "target_date": "2027-12-01"})
    assert other.status_code == 403


def test_a_goal_refuses_a_bad_amount_or_date_aloud(client, people):  # noqa: F811
    h, mine = people["headers"]["member"], people["her"]
    r = client.post(f"/api/members/{mine}/goals", headers=h, json={
        "kind": "education", "amount": 50_000, "target_date": "2001-01-01"})
    assert r.status_code == 422 and r.json()["error"]["speak"]


# ---- her diary ---------------------------------------------------------------------------------

def test_her_income_diary_counts_after_haan_and_nobody_else_reads_it(client, people):  # noqa: F811
    h, mine = people["headers"]["member"], people["her"]
    act = client.post(f"/api/members/{mine}/activities", headers=h, json={"kind": "goats", "name": "bakri palan"})
    assert act.status_code == 200, act.text
    for direction, amount in (("in", 4000), ("out", 500)):
        d = client.post(f"/api/members/{mine}/income", headers=h, json={
            "direction": direction, "amount": amount, "activity_id": act.json()["id"], "note": "bakri"})
        assert d.status_code == 200, d.text
        said = client.post(f"/api/livelihoods/entries/{d.json()['entry_id']}/answer", headers=h, json={"decision": "yes"})
        assert said.json()["result"] == "kept"
    dropped = client.post(f"/api/members/{mine}/income", headers=h, json={"direction": "in", "amount": 9999})
    client.post(f"/api/livelihoods/entries/{dropped.json()['entry_id']}/answer", headers=h, json={"text": "nahi"})
    out = client.get(f"/api/members/{mine}/income", headers=h).json()
    assert (out["income"], out["costs"], out["net"]) == (4000, 500, 3500)
    assert out["lakhpati"]["yearly_estimate"] == 3500 * 12 and out["lakhpati"]["mark"] == 100_000
    for role in ("bookkeeper", "president", "crp"):
        assert client.get(f"/api/members/{mine}/income", headers=people["headers"][role]).status_code == 403


# ---- schemes and readiness ---------------------------------------------------------------------

def test_her_schemes_with_the_crps_help_and_the_groups_readiness(client, people):  # noqa: F811
    mine = people["her"]
    assert len(client.get("/api/schemes", headers=people["headers"]["member"]).json()) == 6
    for role in ("member", "crp"):
        r = client.get(f"/api/members/{mine}/schemes", headers=people["headers"][role])
        assert r.status_code == 200, (role, r.text)
    assert client.get(f"/api/members/{people['other']}/schemes", headers=people["headers"]["member"]).status_code == 403
    joined = client.post(f"/api/members/{mine}/schemes/pmsby", headers=people["headers"]["crp"],
                         json={"status": "active", "valid_until": "2027-05-31"})
    assert joined.status_code == 200, joined.text
    mine_now = client.get(f"/api/members/{mine}/schemes", headers=people["headers"]["member"]).json()
    assert mine_now["enrolled"] == {"pmsby": "active"} and mine_now["calendar"][0]["scheme"] == "pmsby"
    ready = client.get("/api/planner/readiness?want=300000", headers=people["headers"]["member"])
    assert ready.status_code == 200, ready.text
    loan = ready.json()["loan"]
    assert loan["dose"] == 1 and loan["likely_loan"] >= 150_000 and loan["estimate"] is True
    assert {c["name"] for c in ready.json()["funds"]["panchasutra"]} == {
        "meetings", "savings", "lending", "repayment", "accounts"}


def test_a_referral_says_where_to_go_what_to_take_and_links_the_official_page(client):  # noqa: F811
    r = client.get("/api/schemes/ppf/referral")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["source"].startswith("https://www.indiapost.gov.in/") and body["checked"] is False
    assert "डाकघर या बैंक की शाखा" in body["line"]["speak"] and "आधार कार्ड, पैन कार्ड, फ़ोटो" in body["line"]["speak"]
    assert "daakghar ya bank ki shaakha" in body["line"]["show"] and "faisla bank ya daftar" in body["line"]["show"]
    assert client.get("/api/schemes/nothing/referral").status_code == 404


def test_a_rate_shows_only_in_its_quarter_and_only_once_a_person_checked_it():
    from app.planner.rates import Quarter, quarters, rate_for

    checked = Quarter(date(2026, 10, 1), date(2026, 12, 31), "https://example.gov.in/notification", "Asha", {"ppf": 71})
    unchecked = Quarter(date(2027, 1, 1), date(2027, 3, 31), "https://example.gov.in/next", "", {"ppf": 70})
    known = (checked, unchecked)
    assert rate_for("ppf", date(2026, 11, 15), known=known) == {
        "tenths": 71, "from_date": "2026-10-01", "to_date": "2026-12-31", "source": "https://example.gov.in/notification"}
    assert rate_for("ppf", date(2027, 2, 1), known=known) is None          # not checked yet
    assert rate_for("ppf", date(2027, 5, 1), known=known) is None          # no quarter: ask the bank
    assert rate_for("ssy", date(2026, 11, 15), known=known) is None        # not in that notification
    assert isinstance(quarters(), tuple)                                   # the shipped file loads
