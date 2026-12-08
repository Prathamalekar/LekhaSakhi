"""Schema shape and every check from docs/NOTES_ARCHITECTURE.md, "Checking the draft"."""

import json

from app.notes.schema import ALLOWED_KEYWORDS, NotesDraft, gemini_schema

from .conftest import golden, make_checker


def _draft(**overrides) -> NotesDraft:
    base = {"decisions": [], "loan_requests": [], "issues": [], "action_items": [],
            "next_meeting": {"date": None, "place_hi": None, "source_ids": []}, "summary_en": "", "uncertain": []}
    base.update(overrides)
    return NotesDraft.model_validate(base)


def test_schema_is_flat_and_uses_supported_keywords_only():
    schema = gemini_schema()
    text = json.dumps(schema)
    assert "$ref" not in text and "$defs" not in text and "title" not in text

    def keywords(node, acc):
        if isinstance(node, dict):
            for k, v in node.items():
                if k == "properties":
                    for sub in v.values():
                        keywords(sub, acc)
                else:
                    acc.add(k)
                    keywords(v, acc)
        elif isinstance(node, list):
            for n in node:
                keywords(n, acc)
        return acc

    assert keywords(schema, set()) <= ALLOWED_KEYWORDS
    assert "maxItems" not in text      # Gemini Flash-Lite rejects nested array limits; the checker caps lists


def test_more_than_twenty_items_are_capped_by_the_checker():
    c = make_checker(["हैंडपंप खराब है"])
    many = [{"text_hi": f"समस्या {i}", "raised_by": None, "source_ids": ["u1"]} for i in range(25)]
    assert len(c.check(_draft(issues=many)).issues) == 20


def test_gemini_schema_has_no_money_or_attendance_fields():
    props = json.dumps(gemini_schema())
    for word in ("savings", "repayment", "interest", "fine", "balance", "attendance", "present", "cash"):
        assert f'"{word}"' not in props


def test_golden_reply_passes_every_check():
    g = golden("goat_loan")
    r = make_checker(g["utterances"]).check(NotesDraft.model_validate(g["gemini_reply"]))
    assert r.uncertain == [] and r.log == []
    lr = r.loan_requests[0]
    assert (lr.member_name, lr.member_id, lr.amount_requested, lr.status, lr.source_ids) == (
        "Meena", "m-meena", 2000, "approved_by_group", ["u1", "u2"])
    assert (r.next_meeting.date, r.next_meeting.source_ids) == ("2026-12-05", ["u3"])
    assert (r.action_items[0].who, r.action_items[0].who_id) == ("Rekha", "m-rekha")


def test_made_up_source_id_is_removed_and_an_item_left_with_none_is_dropped():
    c = make_checker(["हैंडपंप खराब है"])
    r = c.check(_draft(issues=[
        {"text_hi": "हैंडपंप खराब है।", "raised_by": None, "source_ids": ["u1", "u99"]},
        {"text_hi": "सड़क टूटी है।", "raised_by": None, "source_ids": ["u42"]},
    ]))
    assert [i.source_ids for i in r.issues] == [["u1"]]
    assert any("u99" in line for line in r.log) and any("dropped" in line for line in r.log)


def test_unknown_name_becomes_null_and_adds_an_uncertain_entry():
    c = make_checker(["गीता बात करेगी"])
    r = c.check(_draft(action_items=[{"who": "Geeta", "what_hi": "गीता बात करेगी।", "due_date": None, "source_ids": ["u1"]}]))
    assert r.action_items[0].who is None
    assert r.uncertain[0].reason == "name not recognised"


def test_amount_not_said_moves_to_uncertain():
    c = make_checker(["मीना को लोन चाहिए बकरी के लिए"])
    r = c.check(_draft(loan_requests=[{"member_name": "Meena", "amount_requested": 5000, "purpose_hi": "बकरी के लिए",
                                       "status": "requested", "source_ids": ["u1"]}]))
    assert r.loan_requests == []
    assert r.uncertain[0].reason == "amount not found in what was said"


def test_a_payment_in_the_text_is_removed_so_money_only_comes_from_the_ledger():
    c = make_checker(["सुनीता ने सौ रुपये बचत जमा की", "मीना को लोन देंगे"])
    r = c.check(_draft(decisions=[
        {"text_hi": "सुनीता ने सौ रुपये बचत जमा की।", "text_en": "Sunita deposited 100 savings.", "source_ids": ["u1"]},
        {"text_hi": "मीना को दो हज़ार का लोन देंगे।", "text_en": "Meena will get a loan of 2000.", "source_ids": ["u2"]},
    ], summary_en="Sunita paid 100 rupees savings. The group agreed a loan for Meena."))
    assert [d.source_ids for d in r.decisions] == [["u2"]]      # a loan decision is not a payment
    assert "100" not in r.summary_en and "loan for Meena" in r.summary_en


def test_bad_date_moves_to_uncertain():
    c = make_checker(["अगली बैठक", "रेखा बात करेगी"])
    r = c.check(_draft(
        action_items=[{"who": "Rekha", "what_hi": "रेखा बात करेगी।", "due_date": "2025-01-01", "source_ids": ["u2"]}],
        next_meeting={"date": "2027-12-01", "place_hi": None, "source_ids": ["u1"]}))
    assert r.action_items == [] and r.next_meeting is None
    assert {u.reason for u in r.uncertain} == {"date not valid"}


def test_hindi_is_cleaned_and_limits_apply():
    c = make_checker(["हैंडपंप खराब है"])
    long_issue = "**हैंडपंप** खराब है 🙏 " + "बहुत " * 80
    r = c.check(_draft(issues=[{"text_hi": long_issue, "raised_by": None, "source_ids": ["u1"]},
                               {"text_hi": "The pump is broken", "raised_by": None, "source_ids": ["u1"]}],
                       summary_en=" ".join(["word"] * 120) + "."))
    assert "*" not in r.issues[0].text_hi and "🙏" not in r.issues[0].text_hi and len(r.issues[0].text_hi) <= 201
    assert r.uncertain[0].reason == "text not readable Hindi"       # English text_hi
    assert len(r.summary_en.split()) <= 80
