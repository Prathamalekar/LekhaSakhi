"""The whole notes flow through the API: record, draft, read back, approve, correct, final approval, export."""

from .conftest import FakeModel, golden, start_meeting
from tests.helpers import WITH_CONSENT, member_ids, start_meeting as open_meeting


def test_payment_turns_go_into_the_transcript(app_with):
    client = app_with(None)
    meeting_id = start_meeting(client, [])
    sunita = member_ids(client)["Sunita"]
    client.post("/api/understand", json={"meeting_id": meeting_id, "member_id": sunita, "expect": "amounts",
                                         "alternatives": [{"text": "सौ बचत पाँच सौ किस्त", "confidence": 0.9}]})
    client.post(f"/api/meetings/{meeting_id}/utterances", json={"kind": "discussion", "text": "हैंडपंप खराब है"})
    lines = client.get(f"/api/meetings/{meeting_id}/utterances").json()
    assert [(u["id"], u["kind"]) for u in lines] == [("u1", "payment_turn"), ("u2", "discussion")]
    assert lines[0]["member_id"] == sunita


def test_notes_action_intent():
    from app.voice.parse.intents import notes_action
    assert notes_action("हटा दो") == "remove"
    assert notes_action("सही करो") == "correct"
    assert notes_action("हाँ") is None


def test_full_notes_flow(app_with):
    g = golden("goat_loan")
    client = app_with(FakeModel([g["gemini_reply"], g["gemini_reply"]]))   # second reply: the forced redraft
    meeting_id = start_meeting(client, g["utterances"])
    base = f"/api/meetings/{meeting_id}/notes"

    draft = client.post(f"{base}/draft", json={}).json()
    assert draft["status"] == "draft"

    rb = client.get(f"{base}/readback").json()
    for section in rb["sections"]:
        r = client.post(f"{base}/sections/{section['key']}/approve")
        assert r.status_code == 200 and r.json()["notes"]["section_status"][section["key"]] == "approved"

    # The group corrects the issue in their own words: the section goes back to pending.
    fixed = client.post(f"{base}/items/i1/correct", json={"action": "replace", "text_hi": "हैंडपंप और नल दोनों खराब हैं"}).json()
    issue = fixed["notes"]["notes"]["issues"][0]
    assert issue["text_hi"] == "हैंडपंप और नल दोनों खराब हैं" and issue["edited_by_group"] is True
    assert fixed["notes"]["notes"]["section_status"]["issues"] == "pending"
    assert "हैंडपंप और नल दोनों खराब हैं" in fixed["section"]["speak"]

    # And removes the decision.
    removed = client.post(f"{base}/items/d1/correct", json={"action": "remove"}).json()
    assert removed["notes"]["notes"]["decisions"] == [] and removed["section"] is None
    assert client.post(f"{base}/items/zz9/correct", json={"action": "remove"}).status_code == 404

    approved = client.post(f"{base}/approve").json()
    assert approved["status"] == "approved" and approved["line"]["speak"] == "नोट्स सेव हो गए।"

    # Approved notes are never edited.
    blocked = client.post(f"{base}/items/i1/correct", json={"action": "remove"})
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "notes_approved"

    md = client.get(f"{base}/export?format=md").text
    assert "Status: **approved**" in md and "Meena: ₹2,000" in md and "हैंडपंप और नल दोनों खराब हैं" in md
    assert "## Money (from the ledger)" in md
    js = client.get(f"{base}/export?format=json").json()
    assert js["status"] == "approved" and js["loan_requests"][0]["amount_requested"] == 2000

    # A redraft makes a new version that needs approval again; the approved one stays until then.
    new = client.post(f"{base}/draft", json={"force": True}).json()
    assert new["version"] == approved["version"] + 1 and new["status"] == "draft"


def test_no_notes_yet_is_a_clear_error(app_with):
    client = app_with(None)
    meeting_id = start_meeting(client, [])
    r = client.get(f"/api/meetings/{meeting_id}/notes")
    assert r.status_code == 404 and r.json()["error"]["code"] == "no_notes"


def test_reset_deletes_notes(app_with):
    client = app_with(None)
    meeting_id = start_meeting(client, ["हैंडपंप खराब है"])
    client.post(f"/api/meetings/{meeting_id}/notes/draft", json={})
    client.post("/api/demo/reset", json={"with_demo": True})
    assert client.get(f"/api/meetings/{meeting_id}/notes").status_code == 404


def test_chrome_fragments_are_merged_and_names_resolved_for_gemini(app_with):
    """The group's real recording: one sentence split into six lines, names typed only in English."""
    from .conftest import FakeModel
    reply = {"decisions": [], "loan_requests": [], "issues": [], "action_items": [],
             "next_meeting": {"date": None, "place_hi": None, "source_ids": []},
             "summary_en": "Members discussed repaying Anita's loan to help Sangeeta.",
             "uncertain": [{"text_hi": "अनिता लोन पूरा भरेगी", "reason": "unclear", "source_ids": ["u5"]}]}
    fake = FakeModel([reply])
    client = app_with(fake)
    client.post("/api/demo/reset", json={"with_demo": False})
    client.post("/api/group", json={"name": "United Mahila"})
    for name in ("sangeeta", "anita", "kavita"):
        client.post("/api/members", json={**WITH_CONSENT, "name_roman": name})
    meeting = open_meeting(client, date="2026-11-30")["id"]
    for piece in ["तो अनिता", "मैं चाहता हूं", "की तुम जो लोन ले रही हो वो पुरा भरा जाए", "और", "उस",
                  "भर के हम संगीतइता की मदद करना पसंद करेेंगे"]:
        client.post(f"/api/meetings/{meeting}/utterances", json={"kind": "discussion", "text": piece})
    out = client.post(f"/api/meetings/{meeting}/notes/draft", json={}).json()
    sent = fake.calls[0]
    assert sent.count("[discussion]") == 1                                  # six fragments -> one line, one call
    assert "u1 [discussion]: तो अनिता मैं चाहता हूं की तुम" in sent
    assert "[names: संगीतइता = sangeeta]" in sent                           # only the misspelt name needs a hint
    assert "sangeeta / संगीता" in sent                                       # Devanagari added for English names
    assert out["notes"]["uncertain"][0]["source_ids"] == ["u1"]              # u5 was merged into u1
