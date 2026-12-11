"""reports over HTTP: her passbook (a spoken summary and a PDF), a meeting's minutes and the year-end
accounts as PDFs. Each PDF is made on request and never stored."""

from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from pydantic import BaseModel
from sqlmodel import Session

from ..core.errors import fail
from ..core.settings import Settings
from ..reports.annual import annual_accounts, annual_html, financial_year
from ..reports.minutes import meeting_minutes, minutes_html
from ..reports.passbook import Passbook, member_passbook, passbook_html
from ..reports.render import render_pdf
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
