"""The read-back script: what to speak (Devanagari) and show (Roman), section by section.

Empty sections are skipped. Amounts are spoken as whole words in her language, exactly like the
ledger read-back. Every fixed sentence comes from her language's phrase file; the items' own words
(Gemini's Hindi) go through `tr` when she chose another language (notes.language).
"""

from __future__ import annotations


from collections.abc import Callable

from ..core.phrases import Line, say
from ..voice.readback import date_line, to_words
from .schema import MeetingNotes

ORDER = ("decisions", "loan_requests", "issues", "action_items", "next_meeting", "discussion")


def _date_line(iso: str | None) -> Line | None:
    if not iso:
        return None
    return date_line(iso)


def _numbered(heading: Line, items: list[Line], question: bool = True) -> Line:
    speak = [f"{heading.speak}:"] + [f"{to_words(i + 1)}, {it.speak}।" for i, it in enumerate(items)]
    show = [f"{heading.show}:"] + [f"{i + 1}. {it.show}" for i, it in enumerate(items)]
    if question:
        q = say("notes_section_question")
        speak.append(q.speak)
        show.append(q.show)
    return Line(" ".join(speak), " ".join(show))


Translate = Callable[[str], Line]


def _hindi(text: str, show: str | None = None) -> Line:
    return Line(text, show or text)


def _items(notes: MeetingNotes, key: str, names: dict[str, tuple[str, str]],
           tr: Translate | None = None) -> list[tuple[str, Line]]:
    def words(text: str | None, show: str | None = None) -> Line:
        """An item's own words: in her language when a translator is given, else as written."""
        return tr(text or "") if tr and text else _hindi(text or "", show)

    def name(roman: str | None) -> tuple[str, str]:
        if not roman:
            return say("notes_someone").speak, say("notes_someone").show
        if roman == "group":
            return say("notes_group").speak, say("notes_group").show
        return names.get(roman, (roman, roman))

    out: list[tuple[str, Line]] = []
    if key == "decisions":
        out = [(d.id, words(d.text_hi, d.text_en)) for d in notes.decisions]
    elif key == "loan_requests":
        for lr in notes.loan_requests:
            dev, roman = name(lr.member_name)
            purpose = words(lr.purpose_hi)
            if lr.amount_requested:
                base = say("notes_loan_item", name=(dev, roman), amount=lr.amount_requested, purpose=purpose)
            else:
                base = say("notes_loan_item_no_amount", name=(dev, roman), purpose=purpose)
            status = say(f"notes_status_{lr.status}")
            out.append((lr.id, Line(f"{base.speak.rstrip(', ')}, {status.speak}", f"{base.show.rstrip(', ')}, {status.show}")))
    elif key == "issues":
        out = [(i.id, words(i.text_hi)) for i in notes.issues]
    elif key == "action_items":
        for a in notes.action_items:
            dev, roman = name(a.who)
            when = _date_line(a.due_date)
            what = words(a.what_hi)
            speak = f"{dev}: {what.speak}" + (f", {when.speak} तक" if when else "")
            show = f"{roman}: {what.show}" + (f" (by {when.show})" if when else "")
            out.append((a.id, Line(speak, show)))
    elif key == "next_meeting" and notes.next_meeting:
        nm = notes.next_meeting
        when = _date_line(nm.date)
        place = words(nm.place_hi) if nm.place_hi else None
        parts_speak = [p for p in (when.speak if when else None, place.speak if place else None) if p]
        parts_show = [p for p in (when.show if when else None, place.show if place else None) if p]
        if parts_speak:
            out = [(nm.id, Line(", ".join(parts_speak), ", ".join(parts_show)))]
    elif key == "discussion":
        out = [(d.id, words(d.text_hi)) for d in notes.discussion]
    return out


def script(notes: MeetingNotes, names: dict[str, tuple[str, str]], tr: Translate | None = None) -> dict:
    """names: Roman member name -> (Devanagari, Roman), so names are spoken in Devanagari. `tr` turns
    the items' Hindi words into her language (notes.language); None keeps them as written."""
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
        items = _items(notes, key, names, tr)
        if not items:
            continue
        line = _numbered(say(f"notes_heading_{key}"), [it for _, it in items])
        sections.append({"key": key, "kind": "approve", "status": notes.section_status.get(key, "pending"),
                         "speak": line.speak, "show": line.show,
                         "items": [{"id": i, "number": n + 1, "speak": it.speak, "show": it.show}
                                   for n, (i, it) in enumerate(items)]})
    if notes.uncertain:
        said = [tr(u.text_hi) if tr else _hindi(u.text_hi) for u in notes.uncertain]
        listed = " ".join(f"{to_words(n + 1)}, {s.speak}।" for n, s in enumerate(said))
        shown = " ".join(f"{n + 1}. {s.show}" for n, s in enumerate(said))
        line = say("notes_uncertain", items=Line(listed, shown))
        sections.append({"key": "uncertain", "kind": "uncertain", "status": notes.section_status.get("uncertain", "pending"),
                         "speak": line.speak, "show": line.show,
                         "items": [{"id": u.id, "number": n + 1, "speak": s.speak, "show": f"{s.show} ({u.reason})"}
                                   for n, (u, s) in enumerate(zip(notes.uncertain, said))]})
    intro = say("notes_start")
    if notes.meta.drafted_by == "template" and not notes.discussion and not notes.loan_requests:
        intro = Line(f"{intro.speak} {say('notes_no_discussion').speak}", f"{intro.show} {say('notes_no_discussion').show}")
    return {
        "intro": {"speak": intro.speak, "show": intro.show},
        "money": {"speak": f"{money.speak} {cash.speak}", "show": f"{money.show} {cash.show}"},
        "sections": sections,
        "final": {"speak": say("notes_final").speak, "show": say("notes_final").show},
    }
