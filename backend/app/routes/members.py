from typing import Literal

from fastapi import APIRouter, Depends
from sqlmodel import Session

from ..schemas import BalanceOut
from .common import balance_line, get_session, phrase, the_member

router = APIRouter()


@router.get("/members/{member_id}/balance", response_model=BalanceOut)
def balance(member_id: int, kind: Literal["savings", "loan"] = "savings",
            session: Session = Depends(get_session)) -> BalanceOut:
    """The sentence to speak when she asks "मेरा कितना जमा है?" or "मेरा बाकी बताओ"."""
    amount, line = balance_line(the_member(session, member_id), kind)
    return BalanceOut(member_id=member_id, kind=kind, amount=amount, line=phrase(line))
