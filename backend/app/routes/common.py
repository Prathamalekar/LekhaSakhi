"""Shared lookups for the route files: they stay thin and call language/ledger for the real work."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import date

from fastapi import Depends, Request
from sqlmodel import Session, select

from ..core.database import scope_for, scoped_session
from ..core.time import today as _today
from ..identity import Person, current_person

from ..core.phrases import Line, say
from ..ledger.engine import PENDING, Balance, Entry, GroupRules, Khata, interest_now
from ..ledger.positions import Position, group_totals, position_of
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
    """Today's app runs one SHG: the first one created (VOs and CLFs are groups too)."""
    group = session.exec(select(Group).where(Group.kind == "shg").order_by(Group.id)).first()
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


def rules_of(session: Session, group: Group, day: date | None = None) -> GroupRules:
    """The rules in force on that day (today by default), from the bylaws (registry.bylaws_on)."""
    from ..registry.bylaws import bylaws_on

    rules = bylaws_on(session, group.id, day or _today()).rules
    return GroupRules(rules.compulsory_savings, rules.loan_interest_percent_per_month, rules.meetings_per_month)


def group_khata(session: Session, group: Group) -> Khata:
    """Total bachat + earnings - loans out, from the ledger's postings."""
    totals = group_totals(session, group.id)
    return Khata(savings=totals.savings, earnings=totals.earnings, loans_out=totals.loans_out)


def balance_of(session: Session, member: Member, day: date | None = None) -> Balance:
    """Her savings and loan today, computed from the ledger, with what her loans' schedules say is owed."""
    from ..loans.repayment import owed_for

    position = position_of(session, member.group_id, member.id)
    return Balance(position.savings_total, position.loan, owed_for(session, member.group_id, member.id, day or _today()))


def name_of(member: Member) -> tuple[str, str]:
    """(spoken, shown). A name typed only in English is spoken from its Devanagari transliteration."""
    from ..voice.parse.names import person_from_row
    return person_from_row(member).name_devanagari, member.name_roman


def aliases_of(member: Member, variants: list[str] | None = None) -> list[str]:
    from ..voice.parse.names import person_from_row
    p = person_from_row(member, variants or ())
    return [p.name_devanagari, member.name_roman, *p.aliases]


def member_out(session: Session, member: Member, group: Group, position: Position | None = None,
               rules: GroupRules | None = None) -> MemberOut:
    from ..voice.parse.names import person_from_row
    devanagari = person_from_row(member).name_devanagari      # members added in English get a Hindi spelling
    position = position if position is not None else position_of(session, group.id, member.id)
    rules = rules or rules_of(session, group)
    from ..loans.repayment import owed_for

    owed = owed_for(session, group.id, member.id, _today()) if position.loan else None
    return MemberOut(id=member.id, name_roman=member.name_roman, name_devanagari=devanagari,
                     savings_total=position.savings_total, loan_principal=position.loan,
                     interest_due=interest_now(Balance(position.savings_total, position.loan, owed), rules),
                     status=member.status)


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


def balance_line(session: Session, member: Member, kind: str) -> tuple[int, Line]:
    balance = balance_of(session, member)
    if kind == "loan":
        return balance.loan_principal, say("balance_loan", name=name_of(member), amount=balance.loan_principal)
    return balance.savings_total, say("balance_savings", name=name_of(member), amount=balance.savings_total)


def require_open(meeting: Meeting) -> None:
    """Turns and attendance only while the meeting is open (meetings.states)."""
    from ..meetings.states import require_open as check

    check(meeting)
