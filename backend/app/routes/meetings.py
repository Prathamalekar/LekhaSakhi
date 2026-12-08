"""Meetings over HTTP: start (opening quorum), attendance, summary, cash count, seal (app.meetings)."""

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlmodel import Session, delete, select

from ..approvals.models import OPEN_STATUSES
from ..approvals.proposals import open_proposals
from ..approvals.schemas import ProposalOut
from ..core.audit import audit
from ..core.errors import ApiError
from ..core.phrases import say
from ..core.settings import Settings
from ..export.csv_export import meeting_csv
from ..identity import Person, current_person
from ..identity.roles import require
from ..ledger.engine import CONFIRMED, CORRECTED, PENDING, field_totals
from ..meetings.lifecycle import (OPEN, cash_to_count, count_cash, open_meeting, open_with_reason, present_ids,
                                  proposal_for, propose_seal)
from ..models import Attendance, Meeting, Member
from ..schemas import (AttendanceIn, CashCountIn, CashCountOut, MeetingCreate, MeetingListItem, MeetingOut,
                       MemberSummary, OpenWithReasonIn, SummaryOut)
from .common import (get_session, get_settings, log_event, meeting_rows, phrase, require_open, the_group,
                     the_meeting, to_entry, today)
from .proposals import proposal_out

router = APIRouter()


def meeting_out(session: Session, meeting: Meeting, resumed: bool = False) -> MeetingOut:
    opening = proposal_for(session, meeting, "meeting_open")
    seal = proposal_for(session, meeting, "meeting_seal")
    return MeetingOut(id=meeting.id, number=meeting.number, type=meeting.type, date=meeting.date,
                      status=meeting.status, verified=meeting.verified, opening_reason=meeting.opening_reason,
                      expected_cash=meeting.expected_cash, counted_cash=meeting.counted_cash,
                      cash_reason=meeting.cash_reason, resumed=resumed,
                      present_member_ids=present_ids(session, meeting),
                      opening_proposal_id=opening.id if opening and opening.status in OPEN_STATUSES else None,
                      seal_proposal_id=seal.id if seal and seal.status in OPEN_STATUSES else None,
                      waiting_proposals=len(open_proposals(session, meeting.group_id, meeting.id))
                      if meeting.status == OPEN else 0)


@router.post("/meetings", response_model=MeetingOut)
def start_meeting(body: MeetingCreate | None = None, session: Session = Depends(get_session),
                  settings: Settings = Depends(get_settings), person: Person = Depends(current_person)) -> MeetingOut:
    """A new meeting, waiting for the office bearers' opening fingerprints; or the one already
    being held (so a page reload resumes it). start_new closes that one first."""
    group = the_group(session)
    require(session, person, "run_meeting", group.id)
    day = body.date if body and body.date else today(settings)
    meeting, resumed = open_meeting(session, group.id, day, requested_by=person.id,
                                    start_new=bool(body and body.start_new))
    session.commit()
    return meeting_out(session, meeting, resumed=resumed)


@router.post("/meetings/{meeting_id}/open-with-reason", response_model=MeetingOut)
def open_with_two(meeting_id: str, body: OpenWithReasonIn, session: Session = Depends(get_session),
                  person: Person = Depends(current_person)) -> MeetingOut:
    """Only two office bearers came and signed: open with her spoken reason, marked unverified."""
    meeting = open_with_reason(session, the_meeting(session, meeting_id), body.reason)
    audit(session, "meeting_opened_by_two", person.id, meeting.id, {"reason": meeting.opening_reason})
    session.commit()
    return meeting_out(session, meeting)


@router.get("/meetings", response_model=list[MeetingListItem])
def list_meetings(session: Session = Depends(get_session)) -> list[MeetingListItem]:
    """Recent meetings, newest first, for the home screen."""
    group = the_group(session)
    meetings = session.exec(select(Meeting).where(Meeting.group_id == group.id)
                            .order_by(Meeting.number.desc(), Meeting.id.desc()).limit(20)).all()
    out = []
    for m in meetings:
        rows = [r for r in meeting_rows(session, m.id) if r.status == CONFIRMED]
        out.append(MeetingListItem(id=m.id, number=m.number, date=m.date, status=m.status, verified=m.verified,
                                   expected_cash=m.expected_cash, counted_cash=m.counted_cash,
                                   confirmed_total=sum(r.amount for r in rows),
                                   members_paid=len({r.member_id for r in rows})))
    return out


@router.get("/meetings/{meeting_id}", response_model=MeetingOut)
def one_meeting(meeting_id: str, session: Session = Depends(get_session)) -> MeetingOut:
    return meeting_out(session, the_meeting(session, meeting_id))


@router.put("/meetings/{meeting_id}/attendance")
def set_attendance(meeting_id: str, body: AttendanceIn, session: Session = Depends(get_session)) -> dict:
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
    marks = {a.member_id: a.present for a in session.exec(select(Attendance).where(Attendance.meeting_id == meeting.id)).all()}
    members = session.exec(select(Member).where(Member.group_id == meeting.group_id).order_by(Member.id)).all()
    out = []
    for m in members:
        mine = [r for r in rows if r.member_id == m.id]
        statuses = {r.status for r in mine}
        is_present = marks.get(m.id, True)       # absent only once marked so (signing the opening marks her here)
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
def summary(meeting_id: str, session: Session = Depends(get_session)) -> SummaryOut:
    """Expected cash and each member's status, when closing the meeting."""
    meeting = the_meeting(session, meeting_id)
    expected = cash_to_count(session, meeting)
    return SummaryOut(meeting=meeting_out(session, meeting), expected_cash=expected,
                      members=_member_statuses(session, meeting),
                      line=phrase(say("close_meeting", total=expected)))


@router.post("/meetings/{meeting_id}/cash-count", response_model=CashCountOut)
def cash_count(meeting_id: str, body: CashCountIn, session: Session = Depends(get_session)) -> CashCountOut:
    """The treasurer's count against expected cash. A match, or a difference with its reason,
    closes the money part once no proposal is waiting."""
    meeting = the_meeting(session, meeting_id)
    result = count_cash(session, meeting, counted=body.counted, notes=body.notes, reason=body.reason)
    recheck: list[str] = []
    if result.matches:
        line = say("cash_matches")
    elif result.explained:
        line = say("cash_reason_noted", difference=abs(result.difference))
    else:
        line = say("cash_differs", expected=result.expected, counted=result.counted,
                   difference=abs(result.difference))
        rows = meeting_rows(session, meeting_id)
        recheck = sorted({r.member_id for r in rows if r.status == CORRECTED})
    if result.waiting and not result.closed and (result.matches or result.explained):
        line = say("meeting_proposals_waiting")
    log_event(session, "cash_counted", meeting_id, None, expected=result.expected, counted=result.counted,
              difference=result.difference, explained=result.explained, closed=result.closed)
    session.commit()
    return CashCountOut(matches=result.matches, expected=result.expected, counted=result.counted,
                        difference=result.difference, explained=result.explained, closed=result.closed,
                        waiting_proposals=result.waiting, recheck_member_ids=recheck, line=phrase(line))


@router.post("/meetings/{meeting_id}/seal", response_model=ProposalOut)
def seal(meeting_id: str, session: Session = Depends(get_session),
         person: Person = Depends(current_person)) -> ProposalOut:
    """The seal proposal for a closed meeting: its totals, the books' hash, three fingerprints."""
    p = propose_seal(session, the_meeting(session, meeting_id), requested_by=person.id)
    out = proposal_out(session, p)
    session.commit()
    return out


@router.get("/meetings/{meeting_id}/export.csv")
def export_csv(meeting_id: str, session: Session = Depends(get_session)) -> Response:
    meeting = the_meeting(session, meeting_id)
    group = the_group(session)
    statuses = _member_statuses(session, meeting)
    body = meeting_csv(meeting.date.isoformat(), group.name,
                       [(s.member_id, s.name_roman, s.status) for s in statuses],
                       [to_entry(r) for r in meeting_rows(session, meeting_id)])
    filename = f"lekha-sakhi-meeting-{meeting.number}-{meeting.date.isoformat()}.csv"
    return Response(content=body, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})
