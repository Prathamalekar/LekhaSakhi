"""livelihoods, the rest: her plan to grow her income (the AI drafts, she decides), her diary in a
loan's appraisal (only with her consent, as a share and never as rupees), and her record for the
Digital Aajeevika Register (only with her consent to share with LokOS)."""

from __future__ import annotations

import csv
import io
import json
from datetime import timedelta

import pytest

from app.core.time import today
from app.routes.livelihoods import get_drafter
from tests.identity.test_access import client, people  # noqa: F401  (the fixtures: real phones and roles)


def _consent(client, member_id: str, purpose: str) -> None:  # noqa: F811
    notice = client.get("/api/consent-notice").json()["version"]
    r = client.post(f"/api/members/{member_id}/consents",
                    json={"purposes": [purpose], "said": "haan", "notice_version": notice})
    assert r.status_code == 200, r.text


def _diary(client, people, months: int, income: int = 12_000, costs: int = 2_000,  # noqa: F811
           activity_id: str | None = None) -> None:
    h, mine = people["headers"]["member"], people["her"]
    for m in range(months):
        day = (today() - timedelta(days=31 * m + 1)).isoformat()
        for direction, amount in (("in", income), ("out", costs)):
            d = client.post(f"/api/members/{mine}/income", headers=h, json={
                "direction": direction, "amount": amount, "day": day, "activity_id": activity_id})
            assert d.status_code == 200, d.text
            assert client.post(f"/api/livelihoods/entries/{d.json()['entry_id']}/answer", headers=h,
                               json={"decision": "yes"}).json()["result"] == "kept"


def _capacity(client, member_id: str, amount: int, months: int) -> dict:  # noqa: F811
    asked = client.post("/api/loans/requests", json={"member_id": member_id, "amount": amount, "period_months": months,
                                                     "purpose": "bakri", "utterance": "bakri ke liye"})
    assert asked.status_code == 200, asked.text
    request_id = asked.json()["request"]["id"]
    assert client.post(f"/api/loans/requests/{request_id}/answer", json={"said": "haan"}).status_code == 200
    r = client.post(f"/api/loans/requests/{request_id}/appraise")
    assert r.status_code == 200, r.text
    return next(c for c in r.json()["checks"] if c["key"] == "repayment_capacity")


# ---- her diary in a loan's appraisal ------------------------------------------------------------

def test_her_diary_counts_in_a_loan_only_with_her_consent_and_only_as_a_share(client, people):  # noqa: F811
    her = people["her"]
    _diary(client, people, months=1)
    no_consent = _capacity(client, her, 6_000, 6)
    assert no_consent["ok"] is None and "सहमति" in no_consent["speak"]

    _consent(client, her, "income_for_loans")
    few = _capacity(client, her, 6_000, 6)
    assert few["ok"] is None and "एक महीने" in few["speak"] and "तीन" in few["speak"]

    _diary(client, people, months=3)          # three months of ₹12,000 in and ₹2,000 out (the first month twice)
    fits = _capacity(client, her, 6_000, 6)
    # ₹1,000 principal and ₹60 interest (1% a month) in the first month, against ₹13,333 a month: 8%, rounded up
    assert (fits["ok"], fits["value"], fits["limit"]) == (True, 8, 50)
    heavy = _capacity(client, her, 40_000, 2)
    assert heavy["ok"] is False and heavy["value"] > 50
    for check in (fits, heavy):               # the group hears a share, never her income
        assert "13,333" not in check["show"] and "₹" not in check["show"]


# ---- her plan ------------------------------------------------------------------------------------

def test_a_plan_from_the_template_is_read_back_kept_after_haan_and_hers_alone(client, people):  # noqa: F811
    h, mine = people["headers"]["member"], people["her"]
    act = client.post(f"/api/members/{mine}/activities", headers=h, json={"kind": "goats", "name": "bakri palan"})
    draft = client.post(f"/api/members/{mine}/livelihood-plans", headers=h, json={
        "activity_id": act.json()["id"], "wish": "do aur bakriyan leni hain", "amount_needed": 15_000})
    assert draft.status_code == 200, draft.text
    body = draft.json()
    assert body["source"] == "template" and body["status"] == "draft"
    speak = body["line"]["speak"]
    assert "bakri palan" in speak and "तीन कदम" in speak and "टीका" in speak and "पंद्रह हज़ार" in speak
    assert "हाँ या ना" in speak
    assert client.get(f"/api/members/{mine}/livelihood-plans", headers=h).json() == []    # not yet
    unclear = client.post(f"/api/livelihoods/plans/{body['plan_id']}/answer", headers=h, json={"text": "pata nahi"})
    assert unclear.json()["result"] == "unclear"
    kept = client.post(f"/api/livelihoods/plans/{body['plan_id']}/answer", headers=h, json={"text": "haan"})
    assert kept.json()["result"] == "kept" and "अपने आप" in kept.json()["line"]["speak"]
    (plan,) = client.get(f"/api/members/{mine}/livelihood-plans", headers=h).json()
    assert plan["amount_needed"] == 15_000 and len(plan["steps"]) == 3 and plan["kind"] == "goats"
    for role in ("bookkeeper", "president", "crp"):          # her plan is hers
        assert client.get(f"/api/members/{mine}/livelihood-plans", headers=people["headers"][role]).status_code == 403
        assert client.post(f"/api/livelihoods/plans/{body['plan_id']}/answer", headers=people["headers"][role],
                           json={"text": "haan"}).status_code == 403
    bad = client.post(f"/api/members/{mine}/livelihood-plans", headers=h, json={"kind": "rockets"})
    assert bad.status_code == 422


class Model:
    name = "fake"

    def __init__(self, steps):
        self.steps, self.sent = steps, []

    def extract(self, system_instruction, contents, schema):
        self.sent.append(contents)
        return json.dumps({"steps": self.steps}, ensure_ascii=False)


GOOD = [{"speak": "बकरियों का टीका समय पर लगवाइए।", "show": "Bakriyon ka teeka samay par lagvaaiye."},
        {"speak": "दो और बकरियाँ लेने से पहले बाड़ा बड़ा कीजिए।",
         "show": "Do aur bakriyaan lene se pehle baada bada keejiye."}]


@pytest.mark.parametrize("steps, source", [
    (GOOD, "model"),
    (GOOD + [{"speak": "हर बकरी ₹500 में बेचिए।", "show": "Har bakri ₹500 mein bechiye."}], "template"),   # money
    (GOOD + [{"speak": "पाँच हज़ार का चारा लाइए।", "show": "Paanch hazaar ka chaara laaiye."}],
     "template"),                                                              # not her number
    (GOOD + [{"speak": "Teeka lagvaaiye", "show": "Teeka lagvaaiye"}], "template"),                 # not Devanagari
    (GOOD[:1], "template"),                                                                              # too few
])
def test_the_model_writes_only_words_and_a_broken_lock_falls_back_to_the_template(  # noqa: F811
        client, people, steps, source):  # noqa: F811
    model = Model(steps)
    client.app.dependency_overrides[get_drafter] = lambda: model
    try:
        h, mine = people["headers"]["member"], people["her"]
        r = client.post(f"/api/members/{mine}/livelihood-plans", headers=h,
                        json={"kind": "goats", "wish": "do aur bakriyan, pandrah hazaar lagenge",
                              "amount_needed": 15_000})
        assert r.status_code == 200, r.text
        assert r.json()["source"] == source
        assert json.loads(model.sent[0]) == {"work": "goats", "her_words": "do aur bakriyan, pandrah hazaar lagenge"}
    finally:
        client.app.dependency_overrides.pop(get_drafter, None)


# ---- her record for the Aajeevika Register --------------------------------------------------------

def test_her_aajeevika_record_needs_her_consent_and_keeps_formulas_out(client, people):  # noqa: F811
    h, mine = people["headers"]["member"], people["her"]
    act = client.post(f"/api/members/{mine}/activities", headers=h, json={"kind": "crafts", "name": "=HYPERLINK(1)"})
    _diary(client, people, months=2, income=3_000, costs=1_000, activity_id=act.json()["id"])
    refused = client.get(f"/api/members/{mine}/aajeevika.csv", headers=h)
    assert refused.status_code == 403 and refused.json()["error"]["code"] == "consent_missing"
    _consent(client, mine, "share_with_lokos")
    r = client.get(f"/api/members/{mine}/aajeevika.csv", headers=h)
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/csv")
    rows = list(csv.DictReader(io.StringIO(r.text)))
    assert len(rows) == 2 and {x["activity_type"] for x in rows} == {"crafts"}
    assert all((x["income"], x["costs"], x["net"]) == ("3000", "1000", "2000") for x in rows)
    assert rows[0]["activity_name"] == "'=HYPERLINK(1)"
    assert client.get(f"/api/members/{mine}/aajeevika.csv", headers=people["headers"]["crp"]).status_code == 403
