"""reports over HTTP: her passbook (a spoken summary and a PDF), a meeting's minutes, the year-end
accounts, the month's report, the audit pack and the bank linkage pack as PDFs, and the bank grading
scorecard. Each PDF is made on request and never stored."""

from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from pydantic import BaseModel
from sqlmodel import Session

from ..core.errors import fail
from ..core.settings import Settings
from typing import Any

from ..reports.annual import annual_accounts, annual_html, financial_year
from ..reports.audit import audit_html, audit_pack
from ..reports.linkage import linkage_html, linkage_pack
from ..reports.minutes import meeting_minutes, minutes_html
from ..reports.monthly import month_of, monthly_html, monthly_report
from ..reports.passbook import Passbook, member_passbook, passbook_html
from ..reports.render import render_pdf
from ..reports.scorecard import grading_scorecard
from ..schemas import PhraseOut
from .common import get_session, get_settings, phrase, the_group, the_meeting, the_member, today

router = APIRouter()
PDF = {200: {"content": {"application/pdf": {}}, "description": "The report as a PDF"}}
YEAR = timedelta(days=365)


class PassbookOut(BaseModel):
    member_id: str
    start: date
    end: date
    savings: int
    loan: int
    interest_paid: int
    fines_paid: int
    line: PhraseOut


def _pdf(content: bytes, filename: str) -> Response:
    return Response(content=content, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


def _period(start: date | None, end: date | None, settings: Settings) -> tuple[date, date]:
    end = end or today(settings)
    start = start or end - YEAR
    if start > end:
        fail("bad_period", "report_bad_period", 422)
    return start, end


def _passbook(session: Session, settings: Settings, member_id: str, start: date | None, end: date | None) -> Passbook:
    first, last = _period(start, end, settings)
    return member_passbook(session, the_member(session, member_id), first, last, group_name=the_group(session).name,
                           tz=settings.tz)


@router.get("/members/{member_id}/passbook", response_model=PassbookOut)
def passbook(member_id: str, start: date | None = None, end: date | None = None,
             session: Session = Depends(get_session), settings: Settings = Depends(get_settings)) -> PassbookOut:
    """Her passbook's summary, to say aloud to her (the last year unless a period is given)."""
    book = _passbook(session, settings, member_id, start, end)
    return PassbookOut(member_id=member_id, start=book.start, end=book.end, savings=book.savings, loan=book.loan,
                       interest_paid=book.interest_paid, fines_paid=book.fines_paid, line=phrase(book.line()))


@router.get("/members/{member_id}/passbook.pdf", response_class=Response, responses=PDF)
def passbook_pdf(member_id: str, start: date | None = None, end: date | None = None,
                 session: Session = Depends(get_session), settings: Settings = Depends(get_settings)) -> Response:
    book = _passbook(session, settings, member_id, start, end)
    return _pdf(render_pdf(passbook_html(book)), f"passbook-{book.end.isoformat()}.pdf")


@router.get("/meetings/{meeting_id}/minutes.pdf", response_class=Response, responses=PDF)
def minutes_pdf(meeting_id: str, session: Session = Depends(get_session),
                settings: Settings = Depends(get_settings)) -> Response:
    meeting = the_meeting(session, meeting_id)
    minutes = meeting_minutes(session, meeting, group_name=the_group(session).name, tz=settings.tz)
    return _pdf(render_pdf(minutes_html(minutes)), f"meeting-{meeting.number}-{meeting.date.isoformat()}.pdf")


@router.get("/reports/annual-accounts.pdf", response_class=Response, responses=PDF)
def annual_accounts_pdf(start: date | None = None, end: date | None = None, session: Session = Depends(get_session),
                        settings: Settings = Depends(get_settings)) -> Response:
    """The financial year so far (1 April to today) unless a period is given."""
    year_start, _ = financial_year(today(settings))
    first, last = _period(start or year_start, end, settings)
    group = the_group(session)
    accounts = annual_accounts(session, group.id, first, last, group_name=group.name, tz=settings.tz)
    return _pdf(render_pdf(annual_html(accounts)), f"accounts-{first.isoformat()}-{last.isoformat()}.pdf")


class FactsOut(BaseModel):
    """A report's figures (estimates where `estimate` is true), and the line that says them."""
    facts: dict[str, Any]
    line: PhraseOut


@router.get("/reports/scorecard", response_model=FactsOut)
def scorecard(session: Session = Depends(get_session), settings: Settings = Depends(get_settings)) -> FactsOut:
    """`grading_scorecard`: how a bank would likely grade the group, item by item, and what to fix first."""
    card = grading_scorecard(session, the_group(session), today(settings))
    return FactsOut(facts=card.facts(), line=phrase(card.line()))


def _month(session: Session, settings: Settings, month: str | None):
    try:
        start, end = month_of(month, today(settings))
    except ValueError:
        fail("bad_period", "report_bad_period", 422)
    if start > today(settings):
        fail("bad_period", "report_bad_period", 422)
    group = the_group(session)
    return monthly_report(session, group.id, start, end, group_name=group.name, tz=settings.tz)


@router.get("/reports/monthly", response_model=FactsOut)
def monthly(month: str | None = None, session: Session = Depends(get_session),
            settings: Settings = Depends(get_settings)) -> FactsOut:
    """`monthly_report`: one month (YYYY-MM; last month unless given) in the books' own totals."""
    report = _month(session, settings, month)
    return FactsOut(facts=report.facts(), line=phrase(report.line()))


@router.get("/reports/monthly.pdf", response_class=Response, responses=PDF)
def monthly_pdf(month: str | None = None, session: Session = Depends(get_session),
                settings: Settings = Depends(get_settings)) -> Response:
    report = _month(session, settings, month)
    return _pdf(render_pdf(monthly_html(report)), f"month-{report.start.strftime('%Y-%m')}.pdf")


@router.get("/reports/audit-pack.pdf", response_class=Response, responses=PDF)
def audit_pack_pdf(start: date | None = None, end: date | None = None, session: Session = Depends(get_session),
                   settings: Settings = Depends(get_settings)) -> Response:
    """`audit_pack`: the financial year so far unless a period is given."""
    year_start, _ = financial_year(today(settings))
    first, last = _period(start or year_start, end, settings)
    group = the_group(session)
    pack = audit_pack(session, group.id, first, last, group_name=group.name, rp_id=settings.webauthn_rp_id,
                      tz=settings.tz)
    return _pdf(render_pdf(audit_html(pack)), f"audit-{first.isoformat()}-{last.isoformat()}.pdf")


@router.get("/reports/linkage-pack.pdf", response_class=Response, responses=PDF)
def linkage_pack_pdf(amount: int | None = None, session: Session = Depends(get_session),
                     settings: Settings = Depends(get_settings)) -> Response:
    """`linkage_pack`: for the loan she names (whole rupees), or the likely one from the corpus."""
    if amount is not None and amount <= 0:
        fail("bad_amount", "report_bad_amount", 422)
    pack = linkage_pack(session, the_group(session), today(settings), amount=amount, tz=settings.tz)
    return _pdf(render_pdf(linkage_html(pack)), f"bank-loan-{pack.on.isoformat()}.pdf")
