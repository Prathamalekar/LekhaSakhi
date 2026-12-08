"""The read-back script: what to speak (Devanagari) and show (Roman), section by section.

Empty sections are skipped. Amounts are spoken as whole Hindi words by speak_numbers.py,
exactly like the ledger read-back. Every sentence comes from phrases_hi.json.
"""

from __future__ import annotations

from datetime import date

from ..core.phrases import Line, say
from ..language.speak_numbers import to_hindi_words
from .schema import MeetingNotes

MONTHS_HI = ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"]
MONTHS_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
ORDER = ("decisions", "loan_requests", "issues", "action_items", "next_meeting", "discussion")


def _date_line(iso: str | None) -> Line | None:
    if not iso:
        return None
    d = date.fromisoformat(iso)
    return Line(f"{to_hindi_words(d.day)} {MONTHS_HI[d.month - 1]}", f"{d.day} {MONTHS_EN[d.month - 1]}")


def _numbered(heading: Line, items: list[Line], question: bool = True) -> Line:
    speak = [f"{heading.speak}:"] + [f"{to_hindi_words(i + 1)}, {it.speak}।" for i, it in enumerate(items)]
    show = [f"{heading.show}:"] + [f"{i + 1}. {it.show}" for i, it in enumerate(items)]
    if question:
        q = say("notes_section_question")
        speak.append(q.speak)
        show.append(q.show)
    return Line(" ".join(speak), " ".join(show))


def _items(notes: MeetingNotes, key: str, names: dict[str, tuple[str, str]]) -> list[tuple[str, Line]]:
    def name(roman: str | None) -> tuple[str, str]:
        if not roman:
            return say("notes_someone").speak, say("notes_someone").show
        if roman == "group":
            return say("notes_group").speak, say("notes_group").show
        return names.get(roman, (roman, roman))

    out: list[tuple[str, Line]] = []
    if key == "decisions":
        out = [(d.id, Line(d.text_hi, d.text_en or d.text_hi)) for d in notes.decisions]
    elif key == "loan_requests":
        for lr in notes.loan_requests:
            dev, roman = name(lr.member_name)
            purpose = lr.purpose_hi or ""
            if lr.amount_requested:
                base = say("notes_loan_item", name=(dev, roman), amount=lr.amount_requested, purpose=Line(purpose, purpose))
            else:
                base = say("notes_loan_item_no_amount", name=(dev, roman), purpose=Line(purpose, purpose))
            status = say(f"notes_status_{lr.status}")
            out.append((lr.id, Line(f"{base.speak.rstrip(', ')}, {status.speak}", f"{base.show.rstrip(', ')}, {status.show}")))
    elif key == "issues":
        out = [(i.id, Line(i.text_hi, i.text_hi)) for i in notes.issues]
    elif key == "action_items":
        for a in notes.action_items:
            dev, roman = name(a.who)
            when = _date_line(a.due_date)
            speak = f"{dev}: {a.what_hi}" + (f", {when.speak} तक" if when else "")
            show = f"{roman}: {a.what_hi}" + (f" (by {when.show})" if when else "")
            out.append((a.id, Line(speak, show)))
    elif key == "next_meeting" and notes.next_meeting:
        nm = notes.next_meeting
        when = _date_line(nm.date)
        parts_speak = [p for p in (when.speak if when else None, nm.place_hi) if p]
        parts_show = [p for p in (when.show if when else None, nm.place_hi) if p]
        if parts_speak:
            out = [(nm.id, Line(", ".join(parts_speak), ", ".join(parts_show)))]
    elif key == "discussion":
        out = [(d.id, Line(d.text_hi, d.text_hi)) for d in notes.discussion]
    return out


def script(notes: MeetingNotes, names: dict[str, tuple[str, str]]) -> dict:
    """names: Roman member name -> (Devanagari, Roman), so names are spoken in Devanagari."""
    m = notes.money_summary
    money = (say("notes_money", savings=m.savings, repayment=m.repayment, fine=m.fine) if m.fine
             else say("notes_money_no_fine", savings=m.savings, repayment=m.repayment))
    if m.counted_cash is None:
        cash = say("notes_cash_not_counted")
    elif m.difference == 0:
        cash = say("notes_cash_matched")
    else:
        cash = say("notes_cash_differs", difference=abs(m.difference or 0))
    sections = []
    for key in ORDER:
        items = _items(notes, key, names)
        if not items:
            continue
        line = _numbered(say(f"notes_heading_{key}"), [it for _, it in items])
        sections.append({"key": key, "kind": "approve", "status": notes.section_status.get(key, "pending"),
                         "speak": line.speak, "show": line.show,
                         "items": [{"id": i, "number": n + 1, "speak": it.speak, "show": it.show}
                                   for n, (i, it) in enumerate(items)]})
    if notes.uncertain:
        listed = " ".join(f"{to_hindi_words(n + 1)}, {u.text_hi}।" for n, u in enumerate(notes.uncertain))
        shown = " ".join(f"{n + 1}. {u.text_hi}" for n, u in enumerate(notes.uncertain))
        line = say("notes_uncertain", items=Line(listed, shown))
        sections.append({"key": "uncertain", "kind": "uncertain", "status": notes.section_status.get("uncertain", "pending"),
                         "speak": line.speak, "show": line.show,
                         "items": [{"id": u.id, "number": n + 1, "speak": u.text_hi, "show": f"{u.text_hi} ({u.reason})"}
                                   for n, u in enumerate(notes.uncertain)]})
    intro = say("notes_start")
    if notes.meta.drafted_by == "template" and not notes.discussion and not notes.loan_requests:
        intro = Line(f"{intro.speak} {say('notes_no_discussion').speak}", f"{intro.show} {say('notes_no_discussion').show}")
    return {
        "intro": {"speak": intro.speak, "show": intro.show},
        "money": {"speak": f"{money.speak} {cash.speak}", "show": f"{money.show} {cash.show}"},
        "sections": sections,
        "final": {"speak": say("notes_final").speak, "show": say("notes_final").show},
    }
