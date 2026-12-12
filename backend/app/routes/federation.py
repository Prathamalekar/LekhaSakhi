"""federation: a VO's and a CLF's dashboard, alerts and seal inbox, and the community investment fund.

The rule in routes/access.py is checked in the VO or CLF first (the person's own session). Only
then does the route read the groups under it, through federation.scope.federation_session, and
answer with totals: no member's name or balance leaves these routes.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlmodel import Session

from ..core.audit import audit
from ..core.database import SYSTEM, scoped_session
from ..core.errors import ApiError, api_error
from ..core.settings import Settings
from ..core.time import today as india_today
from ..federation import cif as c
from ..federation.dashboard import Alert, GroupHealth, alert_line, dashboard, summary_line
from ..federation import linking
from ..federation.disputes import advise, escalated_to
from ..federation.models import CifLoan
from ..federation.scope import FEDERATION_KINDS, federation_session
from ..federation.seals import seal_inbox
from ..identity import Person, current_person
from ..models import Group
from ..schemas import PhraseOut
from .common import get_session, get_settings, phrase, today

router = APIRouter()


class AlertOut(BaseModel):
    rule: str
    group_id: str
    group_name: str
    value: int
    line: PhraseOut


class GroupHealthOut(BaseModel):
    group_id: str
    name: str
    kind: str
    status: str
    members: int
    savings: int
    loans_out: int
    cash: int
    last_meeting_on: date | None
    days_since_meeting: int | None
    meetings_held: int
    last_seal_on: date | None
    unsealed_meetings: int
    cash_gap: int | None
    borrowers: int
    late_borrowers: int
    overdue: int
    long_overdue_borrowers: int
    open_flags: int
    panchasutra_ok: int
    panchasutra_known: int
    cif_outstanding: int
    cif_late: int
    cif_days_late: int
    disputes_waiting: int
    grade: str | None
    grade_points: int | None
    alerts: list[AlertOut]


class DashboardOut(BaseModel):
    group_id: str
    name: str
    kind: str
    groups: list[GroupHealthOut]
    totals: dict[str, int]
    alerts: list[AlertOut]
    line: PhraseOut


class SealRowOut(BaseModel):
    seal_id: str
    number: int
    meeting_on: date | None
    sealed_on: date
    present: int
    collected: int
    cash_expected: int
    counted_cash: int


class ShgSealsOut(BaseModel):
    group_id: str
    name: str
    books_ok: bool
    problem: str | None
    seals: list[SealRowOut]
    line: PhraseOut


class SealInboxOut(BaseModel):
    groups: list[ShgSealsOut]


class CifOut(BaseModel):
    cif_id: str
    vo_id: str
    shg_id: str
    shg_name: str
    amount: int
    period_months: int
    purpose: str
    rate_bp_per_year: int
    status: str                         # requested | proposed | active | declined | closed
    reason: str
    proposal_id: str | None
    disbursed_on: date | None
    outstanding: int
    next_due_on: date | None = None     # active loans: the next instalment not paid in full
    next_due: int = 0
    late: int = 0                       # due and not paid
    days_late: int = 0
    line: PhraseOut


class CifListOut(BaseModel):
    loans: list[CifOut]


class CifRequestIn(BaseModel):
    amount: int = Field(strict=True, gt=0)
    period_months: int = Field(strict=True, ge=1, le=c.MAX_MONTHS)
    purpose: str = ""


class CifApproveIn(BaseModel):
    rate_bp_per_year: int = Field(strict=True, ge=0, le=c.MAX_RATE_BP)


class CifDeclineIn(BaseModel):
    reason: str


class CifPaymentIn(BaseModel):
    principal: int = Field(strict=True, ge=0)
    interest: int = Field(default=0, strict=True, ge=0)
    mode: Literal["cash", "bank"] = "bank"
    paid_on: date | None = None


class CifPaymentOut(BaseModel):
    payment_id: str
    cif_id: str
    status: str                         # pending | posted | cancelled
    line: PhraseOut


class CifPaymentAnswerIn(BaseModel):
    said: str


def _alert(a: Alert) -> AlertOut:
    return AlertOut(rule=a.rule, group_id=a.group_id, group_name=a.group_name, value=a.value,
                    line=phrase(alert_line(a)))


def _health(h: GroupHealth) -> GroupHealthOut:
    data = {k: v for k, v in h.__dict__.items() if k != "alerts"}
    return GroupHealthOut(**data, alerts=[_alert(a) for a in h.alerts])


def _federation(session: Session, group_id: str) -> Group:
    group = session.get(Group, group_id)
    if group is None or group.kind not in FEDERATION_KINDS:
        raise api_error("not_a_federation", "federation_not_found", 404)
    return group


def _dues(session: Session, row: CifLoan, day: date) -> dict:
    dues = c.cif_dues(session, row, day)
    if dues is None:
        return {}
    return {"next_due_on": dues.next_due.due_on if dues.next_due else None,
            "next_due": dues.next_due.total if dues.next_due else 0, "late": dues.late, "days_late": dues.days_late}


def _cif_out(session: Session, row: CifLoan, day: date | None = None) -> CifOut:
    shg = session.get(Group, row.shg_id)
    return CifOut(**_dues(session, row, day or india_today()), cif_id=row.id, vo_id=row.group_id,
                  shg_id=row.shg_id, shg_name=shg.name if shg else "",
                  amount=row.amount, period_months=row.period_months, purpose=row.purpose,
                  rate_bp_per_year=row.rate_bp_per_year, status=row.status, reason=row.reason,
                  proposal_id=row.proposal_id, disbursed_on=row.disbursed_on,
                  outstanding=c.outstanding(session, row.group_id, row.shg_id) if row.status == c.ACTIVE else 0,
                  line=phrase(c.cif_line(session, row)))


# ---- The VO's and the CLF's view -----------------------------------------------------------------

@router.get("/federation/{group_id}/dashboard", response_model=DashboardOut)
def federation_dashboard(group_id: str, request: Request, session: Session = Depends(get_session),
                         settings: Settings = Depends(get_settings)):
    """`vo_dashboard` for a VO, `clf_dashboard` for a CLF: each group's health and the alerts."""
    _federation(session, group_id)
    with federation_session(request.app.state.engine, group_id) as fs:
        group = _federation(fs, group_id)
        d = dashboard(fs, group, today(settings))
        return DashboardOut(group_id=d.group_id, name=d.name, kind=d.kind, groups=[_health(h) for h in d.groups],
                            totals=d.totals, alerts=[_alert(a) for a in d.alerts], line=phrase(summary_line(d)))


@router.get("/federation/{group_id}/seals", response_model=SealInboxOut)
def federation_seals(group_id: str, request: Request, session: Session = Depends(get_session),
                     settings: Settings = Depends(get_settings)):
    """The seal inbox (`receive_seal`): each SHG's recent seals and whether its books still hold."""
    from ..core.phrases import Line, say

    _federation(session, group_id)
    with federation_session(request.app.state.engine, group_id) as fs:
        vo = _federation(fs, group_id)
        rows = seal_inbox(fs, vo, today(settings), settings.webauthn_rp_id)
    return SealInboxOut(groups=[
        ShgSealsOut(group_id=r.group_id, name=r.name, books_ok=r.books_ok, problem=r.problem,
                    seals=[SealRowOut(**s.__dict__) for s in r.seals],
                    line=phrase(say("fed_seals_ok" if r.books_ok else "fed_seals_broken", shg=Line(r.name, r.name))))
        for r in rows])


@router.get("/federation/{group_id}/cif", response_model=CifListOut)
def federation_cif(group_id: str, request: Request, session: Session = Depends(get_session),
                   settings: Settings = Depends(get_settings)):
    """The VO's CIF loans and requests, newest first."""
    _federation(session, group_id)
    with federation_session(request.app.state.engine, group_id) as fs:
        return CifListOut(loans=[_cif_out(fs, r, today(settings)) for r in c.cifs_of(fs, vo_id=group_id)])


def _cif(session: Session, cif_id: str) -> CifLoan:
    return c.get_cif(session, cif_id)


@router.post("/federation/cif/{cif_id}/approve", response_model=CifOut)
def approve_cif(cif_id: str, body: CifApproveIn, request: Request, session: Session = Depends(get_session),
                person: Person = Depends(current_person)):
    """`approve_cif`: a proposal for the VO's office bearers; the money moves when they have signed."""
    vo_id = _cif(session, cif_id).group_id
    with federation_session(request.app.state.engine, vo_id) as fs:
        row = c.get_cif(fs, cif_id)
        c.approve_cif(fs, row, rate_bp_per_year=body.rate_bp_per_year, requested_by=person.id)
        audit(fs, "cif_approval_asked", person.id, row.id, {"proposal_id": row.proposal_id})
        out = _cif_out(fs, row)
        fs.commit()
        return out


@router.post("/federation/cif/{cif_id}/decline", response_model=CifOut)
def decline_cif(cif_id: str, body: CifDeclineIn, request: Request, session: Session = Depends(get_session),
                person: Person = Depends(current_person)):
    """The VO says no, with the reason the SHG hears."""
    vo_id = _cif(session, cif_id).group_id
    with federation_session(request.app.state.engine, vo_id) as fs:
        row = c.decline_cif(fs, c.get_cif(fs, cif_id), reason=body.reason)
        audit(fs, "cif_declined", person.id, row.id)
        out = _cif_out(fs, row)
        fs.commit()
        return out


@router.post("/federation/cif/{cif_id}/payments", response_model=CifPaymentOut)
def collect_cif(cif_id: str, body: CifPaymentIn, request: Request, session: Session = Depends(get_session),
                settings: Settings = Depends(get_settings), person: Person = Depends(current_person)):
    """`collect_cif`: what the SHG paid back, read back; it posts after the VO's "haan"."""
    vo_id = _cif(session, cif_id).group_id
    with federation_session(request.app.state.engine, vo_id) as fs:
        payment = c.collect_cif(fs, c.get_cif(fs, cif_id), principal=body.principal, interest=body.interest,
                                mode=body.mode, paid_on=body.paid_on or today(settings), created_by=person.id)
        out = CifPaymentOut(payment_id=payment.id, cif_id=cif_id, status=payment.status,
                            line=phrase(c.payment_read_back(fs, payment)))
        fs.commit()
        return out


@router.post("/federation/cif-payments/{payment_id}/answer", response_model=CifPaymentOut)
def answer_cif_payment(payment_id: str, body: CifPaymentAnswerIn, request: Request,
                       session: Session = Depends(get_session), person: Person = Depends(current_person)):
    """After the read-back: "haan" posts it in the VO's books, "nahi" drops it."""
    from ..core.phrases import say

    vo_id = c.get_payment(session, payment_id).group_id
    with federation_session(request.app.state.engine, vo_id) as fs:
        payment = c.answer_payment(fs, c.get_payment(fs, payment_id), said=body.said, confirmed_by=person.id)
        audit(fs, "cif_payment_answered", person.id, payment.id, {"status": payment.status})
        posted = payment.status == "posted"
        line = c.cif_line(fs, c.get_cif(fs, payment.cif_id)) if posted else say("cif_payment_dropped")
        out = CifPaymentOut(payment_id=payment.id, cif_id=payment.cif_id, status=payment.status, line=phrase(line))
        fs.commit()
        return out


class InstalmentOut(BaseModel):
    number: int
    due_on: date
    principal: int
    interest: int
    total: int
    status: str                         # paid | part | due | late


class CifScheduleOut(BaseModel):
    cif_id: str
    paid: int
    late: int
    days_late: int
    instalments: list[InstalmentOut]
    line: PhraseOut | None


@router.get("/federation/cif/{cif_id}/schedule", response_model=CifScheduleOut)
def cif_schedule(cif_id: str, request: Request, session: Session = Depends(get_session),
                 settings: Settings = Depends(get_settings)):
    """`cif_dues`: an active loan's monthly instalments, each paid, part paid, due or late."""
    vo_id = _cif(session, cif_id).group_id
    day = today(settings)
    with federation_session(request.app.state.engine, vo_id) as fs:
        dues = c.cif_dues(fs, c.get_cif(fs, cif_id), day)
        if dues is None:
            raise api_error("cif_not_active", "cif_not_active", 409)
        rows, running = [], 0
        for item in dues.schedule:
            running += item.total
            status = ("paid" if running <= dues.paid else "part" if running - item.total < dues.paid
                      else "late" if item.due_on < day else "due")
            rows.append(InstalmentOut(number=item.number, due_on=item.due_on, principal=item.principal,
                                      interest=item.interest, total=item.total, status=status))
        line = c.dues_line(dues)
        return CifScheduleOut(cif_id=cif_id, paid=dues.paid, late=dues.late, days_late=dues.days_late,
                              instalments=rows, line=phrase(line) if line else None)


class EscalatedOut(BaseModel):
    dispute_id: str
    shg_id: str
    shg_name: str
    said: str                           # her words: she chose to send them to the VO
    escalation_said: str
    status: str
    escalated_at: datetime | None
    days_waiting: int
    vo_advice: str
    advised_at: datetime | None


class AdviceIn(BaseModel):
    said: str


class AdviceOut(BaseModel):
    dispute: EscalatedOut
    line: PhraseOut


def _escalated(e) -> EscalatedOut:
    d = e.dispute
    return EscalatedOut(dispute_id=d.id, shg_id=d.group_id, shg_name=e.shg_name, said=d.said,
                        escalation_said=d.escalation_said, status=d.status, escalated_at=d.escalated_at,
                        days_waiting=e.days_waiting, vo_advice=d.vo_advice, advised_at=d.advised_at)


@router.get("/federation/{group_id}/disputes", response_model=list[EscalatedOut])
def federation_disputes(group_id: str, request: Request, session: Session = Depends(get_session),
                        settings: Settings = Depends(get_settings)):
    """Disputes members sent to this VO, waiting ones first."""
    _federation(session, group_id)
    with federation_session(request.app.state.engine, group_id) as fs:
        out = [_escalated(e) for e in escalated_to(fs, group_id, today(settings))]
        fs.commit()             # a correction carried out since moved its dispute on
        return out


@router.post("/federation/{group_id}/disputes/{dispute_id}/advice", response_model=AdviceOut)
def advise_dispute(group_id: str, dispute_id: str, body: AdviceIn, request: Request,
                   session: Session = Depends(get_session), settings: Settings = Depends(get_settings),
                   person: Person = Depends(current_person)):
    """The VO's advice, in its words; the SHG settles the dispute in its own meeting."""
    _federation(session, group_id)
    with federation_session(request.app.state.engine, group_id) as fs:
        d, line = advise(fs, group_id, dispute_id, body.said, by=person.id)
        audit(fs, "dispute_advised", person.id, d.id, {"vo_id": group_id})
        found = next(e for e in escalated_to(fs, group_id, today(settings)) if e.dispute.id == d.id)
        out = AdviceOut(dispute=_escalated(found), line=phrase(line))
        fs.commit()
        return out


# ---- The SHG's side ----------------------------------------------------------------------------

@router.post("/groups/{group_id}/cif", response_model=CifOut)
def request_cif(group_id: str, body: CifRequestIn, session: Session = Depends(get_session),
                person: Person = Depends(current_person)):
    """`request_cif`: the SHG asks its VO for the community investment fund."""
    shg = session.get(Group, group_id)
    if shg is None:
        raise api_error("unknown_group", "group_unknown", 404)
    row = c.request_cif(session, shg, amount=body.amount, period_months=body.period_months, purpose=body.purpose,
                        requested_by=person.id)
    audit(session, "cif_requested", person.id, row.id)
    out = CifOut(cif_id=row.id, vo_id=row.group_id, shg_id=row.shg_id, shg_name=shg.name, amount=row.amount,
                 period_months=row.period_months, purpose=row.purpose, rate_bp_per_year=0, status=row.status,
                 reason="", proposal_id=None, disbursed_on=None, outstanding=0,
                 line=phrase(c.cif_line(session, row, vo_view=False)))
    session.commit()
    return out


@router.get("/groups/{group_id}/cif", response_model=CifListOut)
def shg_cif(group_id: str, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)):
    """The SHG's own CIF requests and loans, newest first. The outstanding figure is the VO's books'
    and is not shown here: the SHG's own books say what it owes (loans.group_loans)."""
    if session.get(Group, group_id) is None:
        raise api_error("unknown_group", "group_unknown", 404)
    return CifListOut(loans=[
        CifOut(**_dues(session, r, today(settings)), cif_id=r.id, vo_id=r.group_id, shg_id=r.shg_id, shg_name="",
               amount=r.amount,
               period_months=r.period_months, purpose=r.purpose, rate_bp_per_year=r.rate_bp_per_year,
               status=r.status, reason=r.reason, proposal_id=None, disbursed_on=r.disbursed_on, outstanding=0,
               line=phrase(c.cif_line(session, r, vo_view=False)))
        for r in c.cifs_of(session, shg_id=group_id)])


# ---- Linking a group to its VO or CLF from the app ------------------------------------------------

class LinkCodeOut(BaseModel):
    code: str                           # shown once: the VO tells it to the SHG
    expires_at: datetime
    line: PhraseOut


class LinkCheckIn(BaseModel):
    code: str = Field(max_length=20)


class LinkIn(LinkCheckIn):
    said: str = Field(default="", max_length=200)   # her answer to the read-back


class LinkOut(BaseModel):
    result: str                         # ready (read back) | linked | dropped | unclear
    parent_id: str
    parent_name: str
    parent_kind: str
    line: PhraseOut


@router.post("/federation/{group_id}/link-codes", response_model=LinkCodeOut)
def make_link_code(group_id: str, session: Session = Depends(get_session),
                   person: Person = Depends(current_person)) -> LinkCodeOut:
    """A one-time code (48 hours) the VO's people tell an SHG, so the SHG can link itself from the app."""
    federation = session.get(Group, group_id)
    if federation is None:
        raise api_error("not_a_federation", "federation_not_found", 404)
    row, code, line = linking.make_link_code(session, federation, by=person.id)
    out = LinkCodeOut(code=code, expires_at=row.expires_at, line=phrase(line))
    session.commit()
    return out


def _with_code(request: Request, group_id: str, work):
    """Run `work(system, child)` with the system scope (the route's rule already passed in the child).
    A wrong code counts a try against every open code before it is refused."""
    with scoped_session(request.app.state.engine, SYSTEM) as system:
        child = system.get(Group, group_id)
        if child is None:
            raise api_error("not_found", "federation_not_found", 404)
        try:
            out = work(system, child)
        except ApiError as exc:
            system.rollback()
            if exc.code == "federation_code_wrong":
                linking.count_wrong_try(system)
                system.commit()
            raise
        system.commit()
        return out


@router.post("/groups/{group_id}/federation-link/check", response_model=LinkOut)
def check_federation_link(group_id: str, body: LinkCheckIn, request: Request,
                          person: Person = Depends(current_person)) -> LinkOut:
    """The VO or CLF a code names, read back. Nothing is linked yet."""
    def work(system, child):
        parent, line = linking.check_link_code(system, body.code, child)
        return LinkOut(result="ready", parent_id=parent.id, parent_name=parent.name, parent_kind=parent.kind,
                       line=phrase(line))
    return _with_code(request, group_id, work)


@router.post("/groups/{group_id}/federation-link", response_model=LinkOut)
def link_to_federation_with_code(group_id: str, body: LinkIn, request: Request,
                                 person: Person = Depends(current_person)) -> LinkOut:
    """Her answer to the read-back: only "haan" links the group under the VO or CLF."""
    def work(system, child):
        result, parent, line = linking.link_with_code(system, body.code, child, body.said, by=person.id)
        return LinkOut(result=result, parent_id=parent.id, parent_name=parent.name, parent_kind=parent.kind,
                       line=phrase(line))
    return _with_code(request, group_id, work)
