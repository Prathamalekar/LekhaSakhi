"""Balances from before the group used the app: each member's savings and loan, and the group's
earlier earnings. They enter the books as "opening" entries like any other money.

The cut-off sheet import (registry, with the CRP's check and the office bearers' seal) replaces
this for real groups in the Bank and LokOS stage; until then the setup screens call it directly.
"""

from __future__ import annotations

from sqlmodel import Session

from ..core.errors import fail
from ..core.ids import new_id
from ..core.money import rupees
from .accounts import EARNINGS, accounts_by_code, open_accounts
from .positions import balance_of
from .postings import OPENING, earnings_lines, member_opening_lines, post
from .seals import has_seal


def _not_sealed(session: Session, group_id: str) -> None:
    """Opening balances only before the first seal: after it, a change is a correction."""
    if has_seal(session, group_id):
        fail("books_sealed", "books_sealed", 409)


def open_member(session: Session, group_id: str, member_id: str, *, savings: int, loan: int, created_by: str) -> None:
    """Bring in her savings and loan from before the app, if any (her accounts open with it)."""
    rupees(savings, "savings")
    rupees(loan, "loan")
    if savings or loan:
        _not_sealed(session, group_id)
        post(session, group_id, member_opening_lines(member_id, savings, loan), key=f"opening:member:{member_id}",
             kind=OPENING, created_by=created_by, narration="Opening balance", member_id=member_id)


def earnings_brought_forward(session: Session, group_id: str) -> int:
    account = accounts_by_code(session, group_id).get(EARNINGS)
    return balance_of(session, account) if account else 0


def set_earnings_brought_forward(session: Session, group_id: str, amount: int, *, created_by: str) -> None:
    """Make the earnings from before the app equal `amount`, by posting the difference."""
    rupees(amount, "earnings")
    open_accounts(session, group_id)
    change = amount - earnings_brought_forward(session, group_id)
    if change:
        _not_sealed(session, group_id)
        post(session, group_id, earnings_lines(change), key=f"opening:earnings:{new_id()}", kind=OPENING,
             created_by=created_by, narration="Earnings from before the app")
