"""Template notes, the builder with a fake Gemini (good, broken, timeout), and the read-back script."""

import re

from app.notes.gemini_client import DraftError

from .conftest import FakeModel, golden, start_meeting
from tests.helpers import member_ids


def _draft(client, meeting_id, force=False):
    r = client.post(f"/api/meetings/{meeting_id}/notes/draft", json={"force": force})
    assert r.status_code == 200, r.text
    return r.json()


def test_good_gemini_reply_merges_with_the_ledger(app_with):
    g = golden("goat_loan")
    fake = FakeModel([g["gemini_reply"]])
    client = app_with(fake)
    meeting_id = start_meeting(client, g["utterances"])
    # A confirmed payment in the same meeting: it must appear only in the ledger part.
    tx = client.post("/api/transactions", json={"meeting_id": meeting_id, "member_id": member_ids(client)["Sunita"], "savings": 100, "repayment": 500}).json()
    client.post(f"/api/transactions/{tx['id']}/confirm")

    out = _draft(client, meeting_id)
    notes = out["notes"]
    assert out["drafted_by"] == "fake-gemini" and out["status"] == "draft"
    lr = notes["loan_requests"][0]
    exp = g["expected"]
    assert {k: lr[k] for k in exp["loan_request"]} == exp["loan_request"]
    assert {k: notes["next_meeting"][k] for k in exp["next_meeting"]} == exp["next_meeting"]
    assert notes["issues"][0]["source_ids"] == exp["issue"]["source_ids"]
    assert {k: notes["action_items"][0][k] for k in exp["action_item"]} == exp["action_item"]
    m = notes["money_summary"]
    assert (m["savings"], m["repayment"], m["interest"], m["principal"]) == (100, 500, 50, 450)
    assert "Sunita" in notes["attendance"]["present"]
    # Only discussion was sent: the member list and numbered lines, never the payment.
    sent = fake.calls[0]
    assert "u1 [discussion]: मीना को अगले महीने" in sent and "Meeting date: 2026-11-30" in sent
    assert "payment_turn" not in sent


def test_nothing_new_said_returns_the_same_draft(app_with):
    g = golden("goat_loan")
    fake = FakeModel([g["gemini_reply"], g["gemini_reply"]])
    client = app_with(fake)
    meeting_id = start_meeting(client, g["utterances"])
    first = _draft(client, meeting_id)
    again = _draft(client, meeting_id)
    assert again["version"] == first["version"] and len(fake.calls) == 1
    redraft = _draft(client, meeting_id, force=True)
    assert redraft["version"] == first["version"] + 1 and len(fake.calls) == 2


def test_broken_reply_retries_then_falls_back_to_the_template(app_with):
    g = golden("goat_loan")
    fake = FakeModel(["not json", '{"decisions": "wrong shape"}'])
    client = app_with(fake)
    out = _draft(client, start_meeting(client, g["utterances"]))
    assert len(fake.calls) == 2 and out["drafted_by"] == "template"
    assert "fell_back_to_template" in out["warnings"]
    assert out["line"]["speak"] == "नोट्स साधारण तरीके से बनाए गए।"
    # The template still finds the loan request and the next meeting, and keeps every line.
    notes = out["notes"]
    assert (notes["loan_requests"][0]["member_name"], notes["loan_requests"][0]["amount_requested"]) == ("Meena", 2000)
    assert notes["next_meeting"]["date"] == "2026-12-05"
    assert len(notes["discussion"]) == 5


def test_timeout_retries_once_then_falls_back(app_with):
    fake = FakeModel([DraftError("timeout", "slow"), DraftError("timeout", "slow")])
    client = app_with(fake)
    out = _draft(client, start_meeting(client, ["हैंडपंप खराब है"]))
    assert len(fake.calls) == 2 and out["drafted_by"] == "template"


def test_rejected_key_does_not_retry(app_with):
    fake = FakeModel([DraftError("rejected", "bad key")])
    client = app_with(fake)
    out = _draft(client, start_meeting(client, ["हैंडपंप खराब है"]))
    assert len(fake.calls) == 1 and out["drafted_by"] == "template"


def test_no_key_gives_template_notes_and_config_says_key_not_set(app_with):
    client = app_with(None)
    out = _draft(client, start_meeting(client, ["हैंडपंप खराब है"]))
    assert out["drafted_by"] == "template" and "gemini_key_not_set" in out["warnings"]
    assert out["line"] is None          # no key is normal, not a failure
    notes_cfg = client.get("/api/config").json()["providers"]["notes"]
    assert notes_cfg["options"]["gemini"] == "key not set" and notes_cfg["active"] == "template"


def test_no_discussion_means_gemini_is_not_called(app_with):
    fake = FakeModel([])
    client = app_with(fake)
    out = _draft(client, start_meeting(client, []))
    assert fake.calls == [] and "no_discussion" in out["warnings"]
    rb = client.get(f"/api/meetings/{out['notes']['meeting_id']}/notes/readback").json()
    assert "कोई बातचीत रिकॉर्ड नहीं हुई" in rb["intro"]["speak"]


def test_readback_is_devanagari_says_amounts_as_words_and_skips_empty_sections(app_with):
    g = golden("goat_loan")
    client = app_with(FakeModel([g["gemini_reply"]]))
    meeting_id = start_meeting(client, g["utterances"])
    _draft(client, meeting_id)
    rb = client.get(f"/api/meetings/{meeting_id}/notes/readback").json()
    spoken = [rb["intro"]["speak"], rb["money"]["speak"], rb["final"]["speak"]] + [s["speak"] for s in rb["sections"]]
    for text in spoken:
        assert not re.search(r"[A-Za-z0-9]", text), text
    keys = [s["key"] for s in rb["sections"]]
    assert keys == ["decisions", "loan_requests", "issues", "action_items", "next_meeting"]   # no uncertain, no discussion
    loan = next(s for s in rb["sections"] if s["key"] == "loan_requests")
    assert "मीना, दो हज़ार रुपये का लोन" in loan["speak"] and loan["speak"].endswith("सही है?")
    assert "पाँच दिसंबर" in next(s for s in rb["sections"] if s["key"] == "next_meeting")["speak"]
