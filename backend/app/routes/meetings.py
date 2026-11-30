from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlmodel import Session, delete, select

from ..export.csv_export import meeting_csv
from ..language.speak_numbers import say
from ..ledger.engine import CONFIRMED, CORRECTED, PENDING, field_totals
from ..ledger.reconcile import check_cash, expected_cash
from ..models import Attendance, Meeting, Member
from ..schemas import (ApiError, AttendanceIn, CashCountIn, CashCountOut, MeetingCreate,
                       MeetingListItem, MeetingOut, MemberSummary, SummaryOut)
from ..settings import Settings
from .common import (get_session, get_settings, log_event, meeting_rows, phrase, require_open,
                     the_group, the_meeting, to_entry, today)

router = APIRouter()


def _present_ids(session: Session, meeting_id: int) -> list[int]:
    rows = session.exec(select(Attendance).where(Attendance.meeting_id == meeting_id,
                                                 Attendance.present == True)).all()  # noqa: E712
    return sorted(a.member_id for a in rows)


def meeting_out(session: Session, meeting: Meeting, resumed: bool = False) -> MeetingOut:
    return MeetingOut(id=meeting.id, date=meeting.date, status=meeting.status,
                      expected_cash=meeting.expected_cash, counted_cash=meeting.counted_cash,
                      resumed=resumed, present_member_ids=_present_ids(session, meeting.id))


@router.post("/meetings", response_model=MeetingOut)
def start_meeting(body: MeetingCreate | None = None, session: Session = Depends(get_session),
                  settings: Settings = Depends(get_settings)) -> MeetingOut:
    """New meeting, or the one already open (so a page reload resumes it).

    start_new closes the open meeting first: its pending entries never count, its confirmed ones stay.
    """
    group = the_group(session)
    open_meeting = session.exec(select(Meeting).where(Meeting.group_id == group.id,
                                                      Meeting.status == "open")).first()
    if open_meeting is not None and body and body.start_new:
        open_meeting.expected_cash = expected_cash(to_entry(r) for r in meeting_rows(session, open_meeting.id))
        open_meeting.status = "closed"
        session.add(open_meeting)
        session.commit()
        open_meeting = None
    if open_meeting is not None:
        return meeting_out(session, open_meeting, resumed=True)
    meeting = Meeting(group_id=group.id, date=(body.date if body and body.date else today(settings)))
    session.add(meeting)
    session.commit()
    session.refresh(meeting)
    return meeting_out(session, meeting)


@router.get("/meetings", response_model=list[MeetingListItem])
def list_meetings(session: Session = Depends(get_session)) -> list[MeetingListItem]:
    """Recent meetings, newest first, for the home screen."""
    group = the_group(session)
    meetings = session.exec(select(Meeting).where(Meeting.group_id == group.id)
                            .order_by(Meeting.id.desc()).limit(20)).all()
    out = []
    for m in meetings:
        rows = [r for r in meeting_rows(session, m.id) if r.status == CONFIRMED]
        out.append(MeetingListItem(id=m.id, date=m.date, status=m.status, expected_cash=m.expected_cash,
                                   counted_cash=m.counted_cash, confirmed_total=sum(r.amount for r in rows),
                                   members_paid=len({r.member_id for r in rows})))
    return out


@router.put("/meetings/{meeting_id}/attendance")
def set_attendance(meeting_id: int, body: AttendanceIn, session: Session = Depends(get_session)) -> dict:
    meeting = the_meeting(session, meeting_id)
    require_open(meeting)
    members = session.exec(select(Member).where(Member.group_id == meeting.group_id)).all()
    known = {m.id for m in members}
    unknown = sorted(set(body.present_member_ids) - known)
    if unknown:
        raise ApiError(422, "unknown_member", f"Not in this group: {unknown}")
    present = set(body.present_member_ids)
    session.exec(delete(Attendance).where(Attendance.meeting_id == meeting_id))
    for m in members:
        session.add(Attendance(meeting_id=meeting_id, member_id=m.id, present=m.id in present))
    session.commit()
    return {"ok": True, "present_member_ids": sorted(present)}


def _cash_differs(meeting: Meeting) -> bool:
    return (meeting.counted_cash is not None and meeting.expected_cash is not None
            and meeting.counted_cash != meeting.expected_cash)


def _member_statuses(session: Session, meeting: Meeting) -> list[MemberSummary]:
    rows = meeting_rows(session, meeting.id)
    present = set(_present_ids(session, meeting.id))
    attendance_taken = session.exec(select(Attendance).where(Attendance.meeting_id == meeting.id)).first()
    members = session.exec(select(Member).where(Member.group_id == meeting.group_id).order_by(Member.id)).all()
    out = []
    for m in members:
        mine = [r for r in rows if r.member_id == m.id]
        statuses = {r.status for r in mine}
        is_present = m.id in present or attendance_taken is None
        if PENDING in statuses:
            status = "pending"
        elif CONFIRMED in statuses:
            status = "confirmed"
        else:
            status = "waiting" if is_present else "absent"
        if CORRECTED in statuses and _cash_differs(meeting):
            status = "recheck"
        totals = field_totals([to_entry(r) for r in mine], status=CONFIRMED)
        out.append(MemberSummary(member_id=m.id, name_roman=m.name_roman, present=is_present,
                                 status=status, **totals))
    return out


@router.get("/meetings/{meeting_id}/summary", response_model=SummaryOut)
def summary(meeting_id: int, session: Session = Depends(get_session)) -> SummaryOut:
    """Expected cash and each member's status, when closing the meeting."""
    meeting = the_meeting(session, meeting_id)
    expected = expected_cash(to_entry(r) for r in meeting_rows(session, meeting_id))
    return SummaryOut(meeting=meeting_out(session, meeting), expected_cash=expected,
                      members=_member_statuses(session, meeting),
                      line=phrase(say("close_meeting", total=expected)))


@router.post("/meetings/{meeting_id}/cash-count", response_model=CashCountOut)
def cash_count(meeting_id: int, body: CashCountIn, session: Session = Depends(get_session)) -> CashCountOut:
    """Compare the treasurer's count with expected cash. The meeting closes when they match."""
    meeting = the_meeting(session, meeting_id)
    require_open(meeting)
    result = check_cash([to_entry(r) for r in meeting_rows(session, meeting_id)], body.counted)
    meeting.expected_cash, meeting.counted_cash = result.expected, result.counted
    if result.matches:
        meeting.status = "closed"
        line = say("cash_matches")
    else:
        line = say("cash_differs", expected=result.expected, counted=result.counted,
                   difference=abs(result.difference))
    session.add(meeting)
    log_event(session, "cash_counted", meeting_id, None, expected=result.expected,
              counted=result.counted, difference=result.difference)
    session.commit()
    return CashCountOut(matches=result.matches, expected=result.expected, counted=result.counted,
                        difference=result.difference, recheck_member_ids=result.recheck_member_ids,
                        line=phrase(line))


@router.get("/meetings/{meeting_id}/export.csv")
def export_csv(meeting_id: int, session: Session = Depends(get_session)) -> Response:
    meeting = the_meeting(session, meeting_id)
    group = the_group(session)
    statuses = _member_statuses(session, meeting)
    body = meeting_csv(meeting.date.isoformat(), group.name,
                       [(s.member_id, s.name_roman, s.status) for s in statuses],
                       [to_entry(r) for r in meeting_rows(session, meeting_id)])
    filename = f"bolti-bahi-meeting-{meeting.id}-{meeting.date.isoformat()}.csv"
    return Response(content=body, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})
