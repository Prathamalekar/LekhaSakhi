"""Who came (`mark_attendance`): present or absent as LokOS has it, plus late, a reason, and who
brought an absent member's money.

A member who is not marked counts as present until marked otherwise; signing the opening marks
an office bearer present (approvals). Only active members are marked. A member who paid her own
turn in this meeting was here, so she cannot be marked absent afterwards.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlmodel import Session, select

from ..core.errors import api_error, fail
from ..core.time import now
from ..registry.models import Member
from .models import Attendance, Meeting, Turn
from .states import clean_text, require_open

ACTIVE = "active"


@dataclass(frozen=True)
class Mark:
    member_id: str
    present: bool = True
    late: bool = False
    reason: str = ""


def marks_of(session: Session, meeting: Meeting) -> dict[str, Attendance]:
    return {a.member_id: a for a in session.exec(select(Attendance).where(Attendance.meeting_id == meeting.id)).all()}


def is_present(marks: dict[str, Attendance], member_id: str) -> bool:
    mark = marks.get(member_id)
    return mark is None or mark.present


def present_ids(session: Session, meeting: Meeting) -> list[str]:
    rows = session.exec(select(Attendance).where(Attendance.meeting_id == meeting.id,
                                                 Attendance.present == True)).all()  # noqa: E712
    return sorted(a.member_id for a in rows)


def active_members(session: Session, group_id: str) -> list[Member]:
    return list(session.exec(select(Member).where(Member.group_id == group_id, Member.status == ACTIVE)
                             .order_by(Member.id)).all())


def _paid_here(session: Session, meeting: Meeting, member_id: str) -> bool:
    """She paid her own turn in this meeting (not through someone else)."""
    return session.exec(select(Turn).where(Turn.meeting_id == meeting.id, Turn.member_id == member_id,
                                           Turn.status == "done", Turn.paid_by_member_id.is_(None))  # type: ignore[union-attr]
                        ).first() is not None


def mark_attendance(session: Session, meeting: Meeting, marks: list[Mark], *, marked_by: str) -> list[Attendance]:
    """Record present or absent, late and the reason for each member named. Others are unchanged."""
    require_open(meeting)
    members = {m.id: m for m in session.exec(select(Member).where(Member.group_id == meeting.group_id)).all()}
    existing = marks_of(session, meeting)
    out = []
    for mark in marks:
        member = members.get(mark.member_id)
        if member is None:
            raise api_error("unknown_member", "attendance_unknown_member", 422)
        if member.status != ACTIVE:
            fail("member_not_active", "attendance_member_inactive", 409)
        if mark.late and not mark.present:
            fail("late_but_absent", "attendance_late_absent", 422)
        if not mark.present and _paid_here(session, meeting, member.id):
            fail("paid_here", "attendance_paid_here", 409)
        row = existing.get(member.id) or Attendance(meeting_id=meeting.id, member_id=member.id)
        row.present, row.late = mark.present, mark.late
        row.reason = clean_text(mark.reason, 200) if (not mark.present or mark.late) else ""
        if mark.present:
            row.paid_by_member_id = None
        row.marked_by, row.marked_at = marked_by, now()
        session.add(row)
        out.append(row)
    session.flush()
    return out


def set_present(session: Session, meeting: Meeting, present: set[str], *, marked_by: str) -> list[Attendance]:
    """Today's screen: the ids ticked present, every other active member absent."""
    known = {m.id for m in session.exec(select(Member).where(Member.group_id == meeting.group_id)).all()}
    if present - known:
        fail("unknown_member", "attendance_unknown_member", 422)
    return mark_attendance(session, meeting, [Mark(m.id, m.id in present) for m in active_members(session, meeting.group_id)],
                           marked_by=marked_by)


def note_paid_by(session: Session, meeting: Meeting, member_id: str, paid_by: str, *, marked_by: str) -> Attendance:
    """She is away and another member brought her money: absent, paid through that member."""
    row = session.get(Attendance, (meeting.id, member_id))
    if row is not None and row.present:              # marked here: she pays her own turn
        fail("paid_by_present", "turn_paid_by_present", 409)
    row = row or Attendance(meeting_id=meeting.id, member_id=member_id)
    row.present, row.late, row.paid_by_member_id = False, False, paid_by
    row.marked_by, row.marked_at = marked_by, now()
    session.add(row)
    session.flush()
    return row
