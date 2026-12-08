"""Shared lookups for the route files: they stay thin and call language/ledger for the real work."""

from __future__ import annotations

import json
from collections.abc import Iterator

from fastapi import Depends, Request
from sqlmodel import Session, select

from ..core.database import scope_for, scoped_session
from ..core.time import today as _today
from ..identity import Person, current_person

from ..core.phrases import Line, say
from ..ledger.engine import MEETINGS_PER_MONTH, PENDING, Balance, Entry, GroupRules, Khata, interest_due, khata
from ..models import Event, Group, Meeting, Member, Transaction
from ..core.errors import ApiError
from ..schemas import EntryOut, MemberOut, PhraseOut
from ..core.settings import Settings


def get_session(request: Request, person: Person = Depends(current_person)) -> Iterator[Session]:
    """A database session limited to the current person's groups (row-level security)."""
    with scoped_session(request.app.state.engine, scope_for(person)) as session:
        yield session


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def today(settings: Settings):
    return _today(settings.tz)


def the_group(session: Session) -> Group:
    group = session.exec(select(Group)).first()
    if group is None:
        raise ApiError(404, "no_group", "Abhi koi samooh nahi bana. Pehle samooh banaiye.")
    return group


def the_member(session: Session, member_id: str) -> Member:
    member = session.get(Member, member_id)
    if member is None:
        raise ApiError(404, "unknown_member", f"No member with id {member_id}.")
    return member


def the_meeting(session: Session, meeting_id: str) -> Meeting:
    meeting = session.get(Meeting, meeting_id)
    if meeting is None:
        raise ApiError(404, "unknown_meeting", f"No meeting with id {meeting_id}.")
    return meeting


def rules_of(group: Group) -> GroupRules:
    return GroupRules(group.savings_per_meeting, group.interest_rate_percent_per_month,
                      MEETINGS_PER_MONTH.get(group.meeting_frequency, 1))


def group_khata(session: Session, group: Group) -> Khata:
    """Total bachat + earnings - loans out, from the members and every confirmed interest and fine."""
    members = session.exec(select(Member).where(Member.group_id == group.id)).all()
    ids = [m.id for m in members]
    rows = session.exec(select(Transaction).where(Transaction.member_id.in_(ids))).all() if ids else []
    return khata([balance_of(m) for m in members], group.opening_earnings, [to_entry(r) for r in rows])


def balance_of(member: Member) -> Balance:
    return Balance(member.savings_total, member.loan_principal)


def name_of(member: Member) -> tuple[str, str]:
    """(spoken, shown). A name typed only in English is spoken from its Devanagari transliteration."""
    from ..language.names import person_from_row
    return person_from_row(member).name_devanagari, member.name_roman


def aliases_of(member: Member) -> list[str]:
    from ..language.names import person_from_row
    p = person_from_row(member)
    return [p.name_devanagari, member.name_roman, *p.aliases]


def member_out(member: Member, group: Group) -> MemberOut:
    from ..language.names import person_from_row
    devanagari = person_from_row(member).name_devanagari      # members added in English get a Hindi spelling
    return MemberOut(id=member.id, name_roman=member.name_roman, name_devanagari=devanagari,
                     savings_total=member.savings_total, loan_principal=member.loan_principal,
                     interest_due=interest_due(member.loan_principal, group.interest_rate_percent_per_month,
                                               MEETINGS_PER_MONTH.get(group.meeting_frequency, 1)))


def phrase(line: Line) -> PhraseOut:
    return PhraseOut(speak=line.speak, show=line.show)


def to_entry(row: Transaction) -> Entry:
    return Entry(row.type, row.amount, row.status, row.member_id)


def entry_out(row: Transaction) -> EntryOut:
    return EntryOut(id=row.id, type=row.type, amount=row.amount, status=row.status)


def meeting_rows(session: Session, meeting_id: str) -> list[Transaction]:
    return list(session.exec(select(Transaction).where(Transaction.meeting_id == meeting_id)
                             .order_by(Transaction.id)).all())


def pending_rows(session: Session, meeting_id: str, member_id: str) -> list[Transaction]:
    return list(session.exec(select(Transaction).where(
        Transaction.meeting_id == meeting_id, Transaction.member_id == member_id,
        Transaction.status == PENDING).order_by(Transaction.id)).all())


def log_event(session: Session, kind: str, meeting_id: str | None, member_id: str | None, **detail) -> None:
    """Append to the history. Never updated or deleted (a database trigger enforces it)."""
    session.add(Event(meeting_id=meeting_id, member_id=member_id, kind=kind,
                      detail=json.dumps(detail, ensure_ascii=False, default=str)))


def balance_line(member: Member, kind: str) -> tuple[int, Line]:
    if kind == "loan":
        return member.loan_principal, say("balance_loan", name=name_of(member), amount=member.loan_principal)
    return member.savings_total, say("balance_savings", name=name_of(member), amount=member.savings_total)


def require_open(meeting: Meeting) -> None:
    if meeting.status != "open":
        raise ApiError(409, "meeting_closed", "This meeting is already closed.")
