"""Meetings over HTTP (app.meetings): the calendar, start and opening quorum, attendance, agenda
and dues, group transactions, cash count, close, totals and seal; practice meetings."""

from datetime import date as Date

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlmodel import Session, select

from ..approvals.models import OPEN_STATUSES
from ..approvals.proposals import open_proposals
from ..approvals.schemas import ProposalOut
from ..core.audit import audit
from ..core.errors import fail
from ..core.phrases import say
from ..core.settings import Settings
from ..export.csv_export import meeting_csv
from ..identity import Person, current_person
from ..identity.roles import require
from ..ledger.engine import CONFIRMED, CORRECTED, PENDING, Payment, field_totals
from ..meetings import group_transactions as gtx
from ..meetings import practice
from ..meetings.agenda import build_agenda, dues_of
from ..meetings.attendance import Mark, mark_attendance, marks_of, present_ids, set_present
from ..meetings.cash_check import cash_to_count, count_cash
from ..meetings.lifecycle import OPEN, close_meeting, confirm_opening, open_meeting, proposal_for
from ..meetings.models import GroupTransaction, PracticeMeeting
from ..meetings.schedule import plan_meetings
from ..meetings.schemas import (AgendaItemOut, AgendaOut, AttendanceSetOut, CloseOut, DuesOut, GroupTransactionIn,
                                GroupTransactionOut, MarkOut, MarksIn, MeetingTotalsOut, PlannedOut, PracticeOut,
                                PracticeTurnIn, SaidIn, WithdrawalIn)
from ..meetings.seal import meeting_summary, seal_meeting
from ..models import Attendance, Meeting, Member
from ..schemas import (AttendanceIn, CashCountIn, CashCountOut, MeetingCreate, MeetingListItem, MeetingOut,
                       MemberSummary, OpenWithReasonIn, SummaryOut)
from .common import (get_session, get_settings, log_event, meeting_rows, phrase, the_group, the_meeting,
                     the_member, to_entry, today)
from .proposals import proposal_out
from .transactions import dues_out

router = APIRouter()


def meeting_out(session: Session, meeting: Meeting, resumed: bool = False) -> MeetingOut:
    opening = proposal_for(session, meeting, "meeting_open")
    seal = proposal_for(session, meeting, "meeting_seal")
    return MeetingOut(id=meeting.id, number=meeting.number, type=meeting.type, date=meeting.date,
                      status=meeting.status, verified=meeting.verified, opening_reason=meeting.opening_reason,
                      expected_cash=meeting.expected_cash, counted_cash=meeting.counted_cash,
                      cash_reason=meeting.cash_reason, resumed=resumed,
                      closing_cash=meeting.closing_cash, closing_bank=meeting.closing_bank,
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
    meeting, resumed = open_meeting(session, group.id, day, requested_by=person.id, today=today(settings),
                                    open_signatures=settings.meeting_open_signatures,
                                    device_id=person.device_id, start_new=bool(body and body.start_new))
    session.commit()
    return meeting_out(session, meeting, resumed=resumed)


@router.post("/meetings/{meeting_id}/open-with-reason", response_model=MeetingOut)
def open_with_two(meeting_id: str, body: OpenWithReasonIn, session: Session = Depends(get_session),
                  person: Person = Depends(current_person)) -> MeetingOut:
    """Only two office bearers came and signed: open with her spoken reason, marked unverified."""
    meeting = confirm_opening(session, the_meeting(session, meeting_id), reason=body.reason)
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


@router.get("/meetings/plan", response_model=list[PlannedOut])
def plan(start: Date, end: Date, session: Session = Depends(get_session),
         settings: Settings = Depends(get_settings)) -> list[PlannedOut]:
    """The calendar from the bylaws: planned dates, and the meetings held."""
    group = the_group(session)
    return [PlannedOut(date=p.day, status=p.status, meeting_id=p.meeting_id, number=p.number)
            for p in plan_meetings(session, group.id, start, end, today=today(settings))]


@router.get("/meetings/{meeting_id}", response_model=MeetingOut)
def one_meeting(meeting_id: str, session: Session = Depends(get_session)) -> MeetingOut:
    return meeting_out(session, the_meeting(session, meeting_id))


@router.put("/meetings/{meeting_id}/attendance", response_model=AttendanceSetOut)
def set_attendance(meeting_id: str, body: AttendanceIn, session: Session = Depends(get_session),
                   person: Person = Depends(current_person)) -> dict:
    """Today's screen: the members ticked present; every other active member is absent."""
    present = set(body.present_member_ids)
    set_present(session, the_meeting(session, meeting_id), present, marked_by=person.id)
    session.commit()
    return {"ok": True, "present_member_ids": sorted(present)}


def _mark_out(a: Attendance) -> MarkOut:
    return MarkOut(member_id=a.member_id, present=a.present, late=a.late, reason=a.reason,
                   paid_by_member_id=a.paid_by_member_id)


@router.post("/meetings/{meeting_id}/attendance/marks", response_model=list[MarkOut])
def mark(meeting_id: str, body: MarksIn, session: Session = Depends(get_session),
         person: Person = Depends(current_person)) -> list[MarkOut]:
    """Present or absent, late, and the reason, for the members named."""
    meeting = the_meeting(session, meeting_id)
    require(session, person, "run_meeting", meeting.group_id)
    rows = mark_attendance(session, meeting, [Mark(m.member_id, m.present, m.late, m.reason) for m in body.marks],
                           marked_by=person.id)
    out = [_mark_out(a) for a in rows]
    session.commit()
    return out


@router.get("/meetings/{meeting_id}/attendance", response_model=list[MarkOut])
def attendance(meeting_id: str, session: Session = Depends(get_session)) -> list[MarkOut]:
    return [_mark_out(a) for _, a in sorted(marks_of(session, the_meeting(session, meeting_id)).items())]


@router.get("/meetings/{meeting_id}/agenda", response_model=AgendaOut)
def agenda(meeting_id: str, session: Session = Depends(get_session)) -> AgendaOut:
    """Each member's dues, requests waiting, the group's own dues, and reminders, in that order."""
    meeting = the_meeting(session, meeting_id)
    items = []
    for item in build_agenda(session, meeting):
        dues = dues_out(item.dues, the_member(session, item.member_id)) if item.dues else None
        items.append(AgendaItemOut(kind=item.kind, line=phrase(item.line), member_id=item.member_id, dues=dues,
                                   proposal_id=item.proposal_id))
    return AgendaOut(meeting_id=meeting.id, items=items)


@router.get("/meetings/{meeting_id}/dues/{member_id}", response_model=DuesOut)
def dues(meeting_id: str, member_id: str, session: Session = Depends(get_session)) -> DuesOut:
    meeting = the_meeting(session, meeting_id)
    return dues_out(dues_of(session, meeting, member_id), the_member(session, member_id))


def _group_out(session: Session, row: GroupTransaction) -> GroupTransactionOut:
    return GroupTransactionOut(id=row.id, meeting_id=row.meeting_id, kind=row.kind, amount=row.amount,
                               interest=row.interest, mode=row.mode, institution=row.institution,
                               reference=row.reference, purpose=row.purpose, status=gtx.status_of(session, row),
                               entry_id=row.entry_id, proposal_id=row.proposal_id,
                               read_back=phrase(gtx.read_back(row)))


@router.post("/meetings/{meeting_id}/group-transactions", response_model=GroupTransactionOut)
def add_group_transaction(meeting_id: str, body: GroupTransactionIn, session: Session = Depends(get_session),
                          person: Person = Depends(current_person)) -> GroupTransactionOut:
    """A bank deposit or withdrawal, VO repayment, expense, grant or receipt: read back, waiting for "haan"."""
    meeting = the_meeting(session, meeting_id)
    require(session, person, "run_meeting", meeting.group_id)
    row = gtx.add_group_transaction(session, meeting, body.kind, amount=body.amount, interest=body.interest,
                                    mode=body.mode, institution=body.institution, reference=body.reference,
                                    purpose=body.purpose, created_by=person.id)
    out = _group_out(session, row)
    session.commit()
    return out


@router.get("/meetings/{meeting_id}/group-transactions", response_model=list[GroupTransactionOut])
def group_transactions(meeting_id: str, session: Session = Depends(get_session)) -> list[GroupTransactionOut]:
    return [_group_out(session, r) for r in gtx.of_meeting(session, the_meeting(session, meeting_id))]


@router.post("/group-transactions/{row_id}/confirm", response_model=GroupTransactionOut)
def confirm_group_transaction(row_id: str, body: SaidIn, session: Session = Depends(get_session),
                              person: Person = Depends(current_person)) -> GroupTransactionOut:
    """"haan": money in posts now; money out becomes a proposal for the office bearers. "nahi" cancels."""
    row = gtx.get_group_transaction(session, row_id)
    require(session, person, "run_meeting", row.group_id)
    row = gtx.confirm_group_transaction(session, row, said=body.said, confirmed_by=person.id)
    audit(session, "group_transaction", person.id, row.id, {"kind": row.kind, "status": row.status})
    out = _group_out(session, row)
    session.commit()
    return out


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


@router.post("/meetings/{meeting_id}/close", response_model=CloseOut)
def close(meeting_id: str, session: Session = Depends(get_session),
          person: Person = Depends(current_person)) -> CloseOut:
    """End the money part (after the cash count): the closing cash and bank, and what the seal covers."""
    meeting = the_meeting(session, meeting_id)
    require(session, person, "run_meeting", meeting.group_id)
    close_meeting(session, meeting)
    out = CloseOut(meeting=meeting_out(session, meeting), closing_cash=meeting.closing_cash,
                   closing_bank=meeting.closing_bank, totals=meeting_summary(session, meeting))
    session.commit()
    return out


@router.get("/meetings/{meeting_id}/totals", response_model=MeetingTotalsOut, response_model_exclude_unset=True)
def totals(meeting_id: str, session: Session = Depends(get_session)) -> dict:
    """Totals by head and by member, cash and bank movement, group transactions (what a seal covers)."""
    return meeting_summary(session, the_meeting(session, meeting_id))


@router.post("/meetings/{meeting_id}/seal", response_model=ProposalOut)
def seal(meeting_id: str, session: Session = Depends(get_session),
         person: Person = Depends(current_person)) -> ProposalOut:
    """The seal proposal for a closed meeting: its totals, the books' hash, three fingerprints."""
    p = seal_meeting(session, the_meeting(session, meeting_id), requested_by=person.id)
    out = proposal_out(session, p)
    session.commit()
    return out


@router.post("/meetings/{meeting_id}/withdrawals", response_model=ProposalOut)
def withdrawal(meeting_id: str, body: WithdrawalIn, session: Session = Depends(get_session),
               person: Person = Depends(current_person)) -> ProposalOut:
    """`propose_withdrawal`: read back to her; her own "haan" (/proposals/{id}/consent) sends it
    to two office bearers. Nothing moves until they have signed."""
    from ..ledger.fund_actions import propose_withdrawal

    meeting = the_meeting(session, meeting_id)
    member = the_member(session, body.member_id)
    if member.group_id != meeting.group_id:
        fail("unknown_member", "ledger_unknown_member", 404)
    p = propose_withdrawal(session, meeting.group_id, member.id, body.amount, body.savings_type,
                           meeting_id=meeting.id, requested_by=person.id)
    audit(session, "withdrawal_proposed", person.id, p.id, {"savings_type": body.savings_type})
    out = proposal_out(session, p)
    session.commit()
    return out


@router.get("/meetings/{meeting_id}/export.csv", response_class=Response,
            responses={200: {"content": {"text/csv": {}}, "description": "The meeting as a CSV file"}})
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


# ---- Practice meetings: a copy, never the books -----------------------------------------------

def _practice_out(pm: PracticeMeeting, line=None) -> PracticeOut:
    return PracticeOut(**practice.practice_summary(pm), line=phrase(line) if line else None)


@router.post("/practice-meetings", response_model=PracticeOut)
def start_practice(session: Session = Depends(get_session), settings: Settings = Depends(get_settings),
                   person: Person = Depends(current_person)) -> PracticeOut:
    group = the_group(session)
    require(session, person, "read_group", group.id)
    pm = practice.start_practice_meeting(session, group.id, day=today(settings), started_by=person.id)
    out = _practice_out(pm, say("practice_started"))
    session.commit()
    return out


@router.get("/practice-meetings/{practice_id}", response_model=PracticeOut)
def one_practice(practice_id: str, session: Session = Depends(get_session)) -> PracticeOut:
    return _practice_out(practice.get_practice(session, practice_id))


@router.post("/practice-meetings/{practice_id}/turns", response_model=PracticeOut)
def practice_turn(practice_id: str, body: PracticeTurnIn, session: Session = Depends(get_session)) -> PracticeOut:
    pm = practice.get_practice(session, practice_id)
    line = practice.practice_turn(session, pm, body.member_id,
                                  Payment(savings=body.savings, repayment=body.repayment, fine=body.fine))
    out = _practice_out(pm, line)
    session.commit()
    return out


@router.post("/practice-meetings/{practice_id}/confirm", response_model=PracticeOut)
def practice_confirm(practice_id: str, body: SaidIn, session: Session = Depends(get_session)) -> PracticeOut:
    pm = practice.get_practice(session, practice_id)
    line = practice.practice_confirm(session, pm, body.said)
    out = _practice_out(pm, line)
    session.commit()
    return out


@router.post("/practice-meetings/{practice_id}/end", response_model=PracticeOut)
def end_practice(practice_id: str, session: Session = Depends(get_session)) -> PracticeOut:
    pm = practice.end_practice(session, practice.get_practice(session, practice_id))
    out = _practice_out(pm, say("practice_ended"))
    session.commit()
    return out
