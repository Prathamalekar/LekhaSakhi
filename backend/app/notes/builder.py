"""Collect, call, check, merge, save (docs/NOTES_ARCHITECTURE.md, "Architecture").

Gemini is only the draft step. Everything before and after it is our own code, and every
failure ends in template notes, so the meeting always closes with notes to approve.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable

from pydantic import ValidationError
from sqlmodel import Session, select

from ..ledger.engine import CONFIRMED, CORRECTED, type_totals, field_totals
from ..models import Attendance, Event, Group, Meeting, Member, MeetingNotes as NotesRow, Transaction, Utterance
from ..ledger.engine import Entry
from ..core.settings import Settings
from .checker import Checker
from .gemini_client import DraftError, GeminiClient, NotesModel
from .prompt import PROMPT_VERSION, SYSTEM_INSTRUCTION, Line, MemberFact, build_request
from .schema import (Attendance as AttendanceOut, Correction, MeetingNotes, Meta, MoneySummary,
                     NotesDraft, SECTION_KEYS)
from ..voice.parse.names import person_from_row
from ..registry.members import variants_by_member
from .template import build_template
from ..core.time import now

ModelFactory = Callable[[Settings], NotesModel | None]
DISCUSSION_KINDS = ("discussion", "closing_question")


def default_model_factory(settings: Settings) -> NotesModel | None:
    if not settings.gemini_api_key:
        return None
    return GeminiClient(settings.gemini_api_key, settings.gemini_model, settings.notes_timeout_seconds,
                        settings.gemini_fallback_model)


def _event(session: Session, kind: str, meeting_id: str, **detail) -> None:
    session.add(Event(meeting_id=meeting_id, member_id=None, kind=kind,
                      detail=json.dumps(detail, ensure_ascii=False, default=str)))


def member_facts(session: Session, meeting: Meeting) -> list[MemberFact]:
    members = session.exec(select(Member).where(Member.group_id == meeting.group_id).order_by(Member.id)).all()
    marks = {a.member_id: a.present for a in session.exec(select(Attendance).where(Attendance.meeting_id == meeting.id)).all()}
    variants = variants_by_member(session, meeting.group_id)
    out = []
    for m in members:
        person = person_from_row(m, variants.get(m.id, ()))           # adds a Devanagari spelling for names typed only in English
        out.append(MemberFact(id=m.id, name_roman=m.name_roman, name_devanagari=person.name_devanagari,
                              aliases=list(person.aliases), present=marks.get(m.id, True)))  # not marked: here
    return out


MERGE_GAP_SECONDS = 8


def merge_fragments(utterances: list[Utterance]) -> list[tuple[Utterance, str, list[str]]]:
    """Chrome finalises a phrase at every short pause, so one sentence can arrive as several lines
    ("तो अनिता" / "मैं चाहता हूं" / "और" / ...). Join consecutive lines of the same kind and speaker,
    close in time, when one side is a short fragment (4 words or fewer). Whole sentences stay apart.
    Returns (first utterance, joined text, every u-id it covers)."""
    merged: list[tuple[Utterance, str, list[str]]] = []
    last: Utterance | None = None
    for u in utterances:
        if merged and last is not None:
            first, text, ids = merged[-1]
            close = abs((u.spoken_at - last.spoken_at).total_seconds()) <= MERGE_GAP_SECONDS
            fragment = len(u.text.split()) <= 4 or len(last.text.split()) <= 4
            if (close and fragment and u.kind == first.kind and u.member_id == first.member_id
                    and not text.endswith(("।", "?", "!", "."))):
                merged[-1] = (first, f"{text} {u.text}".strip(), ids + [f"u{u.seq}"])
                last = u
                continue
        merged.append((u, u.text, [f"u{u.seq}"]))
        last = u
    return merged


def ledger_part(session: Session, meeting: Meeting, members: list[MemberFact]) -> tuple[AttendanceOut, MoneySummary, list[Correction]]:
    """Attendance, money and corrections, filled by our code from the ledger. Gemini never writes these."""
    rows = session.exec(select(Transaction).where(Transaction.meeting_id == meeting.id)).all()
    entries = [Entry(r.type, r.amount, r.status, r.member_id) for r in rows]
    types = type_totals(entries, status=CONFIRMED)
    fields = field_totals(entries, status=CONFIRMED)
    expected = sum(e.amount for e in entries if e.status == CONFIRMED)
    counted = meeting.counted_cash
    money = MoneySummary(savings=fields["savings"], repayment=fields["repayment"], interest=types["interest"],
                         principal=types["principal"], fine=fields["fine"], expected_cash=expected,
                         counted_cash=counted, difference=None if counted is None else expected - counted,
                         corrections=sum(1 for e in entries if e.status == CORRECTED))
    names = {m.id: m.name_roman for m in members}
    corrections = []
    for ev in session.exec(select(Event).where(Event.meeting_id == meeting.id, Event.kind == "corrected")).all():
        d = json.loads(ev.detail or "{}")
        if "field" in d:
            corrections.append(Correction(member_name=names.get(ev.member_id, "?"), field=d["field"],
                                          old_amount=int(d.get("old_amount", 0)), new_amount=int(d.get("new_amount", 0))))
    attendance = AttendanceOut(present=[m.name_roman for m in members if m.present],
                               absent=[m.name_roman for m in members if not m.present])
    return attendance, money, corrections


def latest(session: Session, meeting_id: str) -> NotesRow | None:
    return session.exec(select(NotesRow).where(NotesRow.meeting_id == meeting_id).order_by(NotesRow.version.desc())).first()


def _call_model(model: NotesModel, request: str, sleep: Callable[[float], None]) -> tuple[NotesDraft | None, list[str], str]:
    """Up to two tries. Returns (draft or None, warnings, raw reply)."""
    warnings: list[str] = []
    raw = ""
    for attempt in (1, 2):
        try:
            raw = model.draft(SYSTEM_INSTRUCTION, request)
            return NotesDraft.model_validate_json(raw), warnings, raw
        except ValidationError:
            warnings.append(f"gemini_invalid_reply_attempt_{attempt}")
            retry = True
        except DraftError as exc:
            warnings.append(f"gemini_{exc.kind}_attempt_{attempt}")
            retry = exc.retryable
        if not retry or attempt == 2:
            break
        sleep(2)
    return None, warnings, raw


def draft_notes(session: Session, meeting: Meeting, settings: Settings, factory: ModelFactory = default_model_factory,
                force: bool = False, sleep: Callable[[float], None] = time.sleep) -> NotesRow:
    group = session.get(Group, meeting.group_id)
    utterances = session.exec(select(Utterance).where(Utterance.meeting_id == meeting.id).order_by(Utterance.seq)).all()
    last_seq = utterances[-1].seq if utterances else 0
    current = latest(session, meeting.id)
    if current is not None and not force:
        meta = json.loads(current.notes_json)["meta"]
        if meta.get("last_seq", 0) == last_seq:
            return current     # nothing new was said: keep the existing draft (or approved notes)

    members = member_facts(session, meeting)
    member_names = {m.id: m.name_roman for m in members}
    discussion = [u for u in utterances if u.kind in DISCUSSION_KINDS]
    warnings: list[str] = []
    if len(discussion) > settings.notes_max_utterances:
        warnings.append(f"only the last {settings.notes_max_utterances} lines were used")
        discussion = discussion[-settings.notes_max_utterances:]
    merged = merge_fragments(discussion)
    lines = [Line(uid=f"u{first.seq}", kind=first.kind, speaker=member_names.get(first.member_id), text=text)
             for first, text, _ids in merged]
    covered = {uid: f"u{first.seq}" for first, _t, ids in merged for uid in ids}   # u5 -> u2 if u5 was merged into u2
    checker = Checker(members, meeting.date, {l.uid: l.text for l in lines}, covered)
    _event(session, "notes_requested", meeting.id, lines=len(lines), force=force)

    drafted_by = "template"
    result = None
    model = factory(settings) if lines else None
    if not lines:
        warnings.append("no_discussion")
    elif model is None:
        warnings.append("gemini_key_not_set")
    else:
        request = build_request(group.name, meeting.date.isoformat(), members, lines, checker.index)
        draft, call_warnings, raw = _call_model(model, request, sleep)
        warnings += call_warnings
        if draft is not None:
            result = checker.check(draft)
            drafted_by = model.model_id
            _event(session, "notes_drafted", meeting.id, drafted_by=drafted_by, raw_reply=raw[:20000])
            if result.log:
                _event(session, "notes_check_failed", meeting.id, checks=result.log)
        else:
            warnings.append("fell_back_to_template")
            _event(session, "notes_check_failed", meeting.id, checks=call_warnings, raw_reply=raw[:2000])

    discussion_lines = []
    if result is None:
        result, discussion_lines = build_template(lines, checker, meeting.date,
                                                  {f"u{first.seq}": first.member_id for first, _t, _i in merged})
        _event(session, "notes_drafted", meeting.id, drafted_by="template", warnings=warnings)

    attendance, money, corrections = ledger_part(session, meeting, members)
    notes = MeetingNotes(
        meeting_id=meeting.id, group_name=group.name, date=meeting.date.isoformat(),
        attendance=attendance, money_summary=money, corrections=corrections,
        decisions=result.decisions, loan_requests=result.loan_requests, issues=result.issues,
        action_items=result.action_items, next_meeting=result.next_meeting, discussion=discussion_lines,
        summary_en=result.summary_en, uncertain=result.uncertain,
        section_status=dict.fromkeys(SECTION_KEYS, "pending"),
        meta=Meta(drafted_by=drafted_by, prompt_version=PROMPT_VERSION,
                  created_at=now().isoformat(), last_seq=last_seq, warnings=warnings))

    for old in session.exec(select(NotesRow).where(NotesRow.meeting_id == meeting.id, NotesRow.status == "draft")).all():
        old.status = "superseded"
        session.add(old)
    row = NotesRow(meeting_id=meeting.id, version=(current.version + 1) if current else 1, status="draft",
                   drafted_by=drafted_by, prompt_version=PROMPT_VERSION, schema_version=notes.meta.schema_version,
                   notes_json=notes.model_dump_json())
    session.add(row)
    session.commit()
    session.refresh(row)
    return row
