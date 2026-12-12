from typing import Literal

from fastapi import APIRouter, Depends
from sqlmodel import Session, delete, select

from ..identity import Person, current_person
from ..identity.consent import member_has_identity_records
from ..identity.roles import person_for_member
from ..ledger.models import Account
from ..ledger.opening import open_member
from ..models import Attendance, Event, Transaction
from ..core.errors import ApiError, fail
from ..core.settings import Settings
from ..registry.members import add_member as registry_add_member
from ..registry.models import BankAccount
from ..schemas import BalanceOut, MemberIn, MemberOut, OkOut
from .common import balance_line, get_session, get_settings, member_out, phrase, the_group, the_member

router = APIRouter()


@router.get("/members/{member_id}/balance", response_model=BalanceOut)
def balance(member_id: str, kind: Literal["savings", "loan"] = "savings",
            session: Session = Depends(get_session)) -> BalanceOut:
    """The sentence to speak when she asks "मेरा कितना जमा है?" or "मेरा बाकी बताओ"."""
    amount, line = balance_line(session, the_member(session, member_id), kind)
    return BalanceOut(member_id=member_id, kind=kind, amount=amount, line=phrase(line))


@router.post("/members", response_model=MemberOut)
def add_member(body: MemberIn, session: Session = Depends(get_session), settings: Settings = Depends(get_settings),
               person: Person = Depends(current_person)) -> MemberOut:
    """Add a member after her spoken consent, with her opening savings and loan (whole rupees)."""
    group = the_group(session)
    if body.consent is None:
        fail("consent_missing", "consent_missing", 403)
    member = registry_add_member(session, group.id, body.name_roman, consent=body.consent.model_dump(),
                                 added_by=person.id, name_devanagari=body.name_devanagari, variants=body.aliases,
                                 settings=settings)
    open_member(session, group.id, member.id, savings=body.savings_total, loan=body.loan_principal,
                created_by=person.id)
    session.commit()
    return member_out(session, member, group)


@router.delete("/members/{member_id}", response_model=OkOut)
def remove_member(member_id: str, session: Session = Depends(get_session)) -> dict:
    """Remove a member added by mistake. Refused once she has any entry: history is never erased."""
    member = the_member(session, member_id)
    has_entries = session.exec(select(Transaction).where(Transaction.member_id == member_id)).first()
    has_events = session.exec(select(Event).where(Event.member_id == member_id)).first()
    has_role = person_for_member(session, member.group_id, member_id)
    has_books = session.exec(select(Account).where(Account.member_id == member_id)).first()
    has_identity = member_has_identity_records(session, member_id)
    has_bank = session.exec(select(BankAccount).where(BankAccount.member_id == member_id)).first()
    if has_entries or has_events or has_role or has_books or has_identity or has_bank:
        raise ApiError(409, "has_history", f"{member.name_roman} ka hisaab ban chuka hai, isliye hata nahi sakte.")
    session.exec(delete(Attendance).where(Attendance.member_id == member_id))
    session.delete(member)          # her name variants and consent rows go with her (cascade)
    session.commit()
    return {"ok": True}
