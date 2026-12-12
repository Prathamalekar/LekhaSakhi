"""Meeting notes: draft (Gemini or template), read back, approve section by section, correct, export."""

import json

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from sqlmodel import Session, select

from ..core.phrases import say
from ..voice.readback import format_rupees
from ..models import Member, MeetingNotes as NotesRow
from ..notes import builder
from ..notes.readback import script
from ..notes.schema import SECTION_KEYS, MeetingNotes
from ..core.errors import ApiError
from ..schemas import DraftIn, NoteCorrectedOut, NoteCorrectIn, NotesOut, NotesReadbackOut
from ..core.settings import Settings
from .common import get_session, get_settings, log_event, phrase, the_meeting
from ..core.time import now

router = APIRouter()

TEXT_FIELD = {"decisions": "text_hi", "loan_requests": "purpose_hi", "issues": "text_hi",
              "action_items": "what_hi", "discussion": "text_hi", "uncertain": "text_hi"}
ITEM_PREFIX = {"d": "decisions", "l": "loan_requests", "i": "issues", "a": "action_items",
               "t": "discussion", "q": "uncertain", "n": "next_meeting"}


def _out(row: NotesRow) -> NotesOut:
    notes = json.loads(row.notes_json)
    warnings = notes["meta"].get("warnings", [])
    failed = any(w.startswith("gemini_") and w != "gemini_key_not_set" for w in warnings)
    return NotesOut(version=row.version, status=row.status, drafted_by=row.drafted_by, warnings=warnings,
                    notes=notes, line=phrase(say("notes_simple")) if failed and row.drafted_by == "template" else None)


def _latest(session: Session, meeting_id: str) -> NotesRow:
    row = builder.latest(session, meeting_id)
    if row is None:
        raise ApiError(404, "no_notes", "Is meeting ke notes abhi nahi bane.")
    return row


def _editable(session: Session, meeting_id: str) -> tuple[NotesRow, MeetingNotes]:
    row = _latest(session, meeting_id)
    if row.status != "draft":
        raise ApiError(409, "notes_approved", "Yeh notes pakke ho chuke hain. Badalne ke liye naya draft banaiye.")
    return row, MeetingNotes.model_validate_json(row.notes_json)


def _save(session: Session, row: NotesRow, notes: MeetingNotes) -> None:
    row.notes_json = notes.model_dump_json()
    session.add(row)


def _names(session: Session, notes: MeetingNotes, group_id: str) -> dict[str, tuple[str, str]]:
    members = session.exec(select(Member).where(Member.group_id == group_id)).all()
    return {m.name_roman: (m.name_devanagari, m.name_roman) for m in members}


@router.post("/meetings/{meeting_id}/notes/draft", response_model=NotesOut)
def draft(meeting_id: str, request: Request, body: DraftIn | None = None, session: Session = Depends(get_session),
          settings: Settings = Depends(get_settings)) -> NotesOut:
    """Gemini drafts (or the template, with no key or on failure). Returns the existing draft if nothing new was said."""
    meeting = the_meeting(session, meeting_id)
    factory = getattr(request.app.state, "notes_model_factory", builder.default_model_factory)
    sleep = getattr(request.app.state, "notes_sleep", None)
    kwargs = {"sleep": sleep} if sleep else {}
    row = builder.draft_notes(session, meeting, settings, factory, force=bool(body and body.force), **kwargs)
    return _out(row)


@router.get("/meetings/{meeting_id}/notes", response_model=NotesOut)
def get_notes(meeting_id: str, session: Session = Depends(get_session)) -> NotesOut:
    the_meeting(session, meeting_id)
    return _out(_latest(session, meeting_id))


def get_notes_translator(settings: Settings = Depends(get_settings)):
    """`notes_in_language`: the items' words in her language (X-Language), or None (Hindi, or no Sarvam)."""
    from ..core.language import current
    from ..notes.language import for_language

    return for_language(settings, current())


@router.get("/meetings/{meeting_id}/notes/readback", response_model=NotesReadbackOut)
def readback(meeting_id: str, session: Session = Depends(get_session), tr=Depends(get_notes_translator)) -> dict:
    """Per section: the words to speak, the Roman to show, and its numbered items, in her language."""
    meeting = the_meeting(session, meeting_id)
    row = _latest(session, meeting_id)
    notes = MeetingNotes.model_validate_json(row.notes_json)
    return {"version": row.version, "status": row.status, "drafted_by": row.drafted_by,
            **script(notes, _names(session, notes, meeting.group_id), tr)}


@router.post("/meetings/{meeting_id}/notes/sections/{key}/approve", response_model=NotesOut)
def approve_section(meeting_id: str, key: str, session: Session = Depends(get_session)) -> NotesOut:
    if key not in SECTION_KEYS:
        raise ApiError(404, "unknown_section", f"No notes section {key}.")
    row, notes = _editable(session, meeting_id)
    notes.section_status[key] = "approved"
    _save(session, row, notes)
    log_event(session, "notes_section_approved", meeting_id, None, section=key, version=row.version)
    session.commit()
    return _out(row)


@router.post("/meetings/{meeting_id}/notes/items/{item_id}/correct", response_model=NoteCorrectedOut)
def correct_item(meeting_id: str, item_id: str, body: NoteCorrectIn, session: Session = Depends(get_session)) -> dict:
    """Remove an item, or replace its text with the group's own words. Gemini is not called again."""
    meeting = the_meeting(session, meeting_id)
    row, notes = _editable(session, meeting_id)
    key = ITEM_PREFIX.get(item_id[:1])
    if key is None:
        raise ApiError(404, "unknown_item", f"No notes item {item_id}.")
    text = " ".join(body.text_hi.split())
    if body.action == "replace" and not text:
        raise ApiError(422, "text_required", "Nayi baat bolni ya likhni hogi.")

    if key == "next_meeting":
        if notes.next_meeting is None or notes.next_meeting.id != item_id:
            raise ApiError(404, "unknown_item", f"No notes item {item_id}.")
        if body.action == "remove":
            notes.next_meeting = None
        else:
            notes.next_meeting.place_hi = text
            notes.next_meeting.edited_by_group = True
    else:
        items = getattr(notes, key)
        found = next((i for i in items if i.id == item_id), None)
        if found is None:
            raise ApiError(404, "unknown_item", f"No notes item {item_id}.")
        old = getattr(found, TEXT_FIELD[key])
        if body.action == "remove":
            items.remove(found)
        else:
            setattr(found, TEXT_FIELD[key], text)
            found.edited_by_group = True
            if key == "decisions":
                found.text_en = f"(edited by the group) {found.text_en}"
        log_event(session, "notes_item_corrected", meeting_id, None, item=item_id, action=body.action,
                  old=old, new=text if body.action == "replace" else None, version=row.version)
    notes.section_status[key] = "pending"     # the section is read again
    _save(session, row, notes)
    session.commit()
    rb = script(notes, _names(session, notes, meeting.group_id))
    section = next((s for s in rb["sections"] if s["key"] == key), None)
    return {"section_key": key, "section": section, "notes": _out(row).model_dump()}


@router.post("/meetings/{meeting_id}/notes/approve", response_model=NotesOut)
def approve(meeting_id: str, session: Session = Depends(get_session)) -> NotesOut:
    """The final "haan": save as approved. Earlier approved versions become superseded."""
    row, notes = _editable(session, meeting_id)
    for old in session.exec(select(NotesRow).where(NotesRow.meeting_id == meeting_id,
                                                   NotesRow.status == "approved")).all():
        old.status = "superseded"
        session.add(old)
    row.status = "approved"
    row.approved_at = now()
    session.add(row)
    log_event(session, "notes_approved", meeting_id, None, version=row.version, drafted_by=row.drafted_by)
    session.commit()
    out = _out(row)
    out.line = phrase(say("notes_saved"))
    return out


def _markdown(notes: MeetingNotes, row: NotesRow) -> str:
    m = notes.money_summary
    out = [f"# {notes.group_name}: meeting notes, {notes.date}", "",
           f"Status: **{row.status}** · drafted by {row.drafted_by} · version {row.version}", "",
           "## Attendance", f"Present ({len(notes.attendance.present)}): {', '.join(notes.attendance.present) or '-'}",
           f"Absent ({len(notes.attendance.absent)}): {', '.join(notes.attendance.absent) or '-'}", "",
           "## Money (from the ledger)",
           f"- Savings: {format_rupees(m.savings)}",
           f"- Repayments: {format_rupees(m.repayment)} (interest {format_rupees(m.interest)}, principal {format_rupees(m.principal)})",
           f"- Fines: {format_rupees(m.fine)}",
           f"- Expected cash: {format_rupees(m.expected_cash)}"
           + (f", counted {format_rupees(m.counted_cash)}, difference {format_rupees(m.difference or 0)}" if m.counted_cash is not None else ", not counted"),
           f"- Corrections during the meeting: {m.corrections}", ""]
    if notes.summary_en:
        out += ["## Summary", notes.summary_en, ""]

    def section(title: str, lines: list[str]) -> None:
        if lines:
            out.extend([f"## {title}", *[f"- {l}" for l in lines], ""])

    src = lambda ids: f" _({', '.join(ids)})_"  # noqa: E731
    section("Decisions", [f"{d.text_hi} — {d.text_en}{src(d.source_ids)}" for d in notes.decisions])
    section("Loan requests", [f"{lr.member_name or 'Unknown'}: "
                              f"{format_rupees(lr.amount_requested) if lr.amount_requested else 'amount not said'}, "
                              f"{lr.purpose_hi} [{lr.status}]{src(lr.source_ids)}" for lr in notes.loan_requests])
    section("Issues", [f"{i.text_hi}{f' (raised by {i.raised_by})' if i.raised_by else ''}{src(i.source_ids)}" for i in notes.issues])
    section("Action items", [f"{a.who or 'Someone'}: {a.what_hi}{f' by {a.due_date}' if a.due_date else ''}{src(a.source_ids)}"
                             for a in notes.action_items])
    if notes.next_meeting:
        section("Next meeting", [f"{notes.next_meeting.date or 'date not set'}, {notes.next_meeting.place_hi or 'place not said'}"])
    section("Discussion", [f"{d.member_name + ': ' if d.member_name else ''}{d.text_hi}{src(d.source_ids)}" for d in notes.discussion])
    section("To check", [f"{u.text_hi} ({u.reason}){src(u.source_ids)}" for u in notes.uncertain])
    return "\n".join(out)


@router.get("/meetings/{meeting_id}/notes/export", response_class=Response,
            responses={200: {"content": {"text/markdown": {}, "application/json": {}},
                             "description": "The notes as Markdown, or as JSON with ?format=json"}})
def export(meeting_id: str, format: str = "md", session: Session = Depends(get_session)) -> Response:
    the_meeting(session, meeting_id)
    row = _latest(session, meeting_id)
    notes = MeetingNotes.model_validate_json(row.notes_json)
    stem = f"meeting-{meeting_id}-notes-v{row.version}"
    if format == "json":
        return Response(json.dumps({"status": row.status, "version": row.version, **notes.model_dump()},
                                   ensure_ascii=False, indent=2), media_type="application/json; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{stem}.json"'})
    return Response(_markdown(notes, row), media_type="text/markdown; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{stem}.md"'})
