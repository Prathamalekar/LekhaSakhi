"""Bank accounts of the group or of a member. The full number is kept only encrypted
(core.crypto, context "bank_account:<id>"); everywhere else it is masked to its last four digits.
One primary account per group, and one per member."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from sqlmodel import Session, select

from ..core.crypto import open_field, seal_field
from ..core.errors import fail
from ..core.ids import new_id
from ..core.settings import Settings
from ..core.time import today
from .models import BankAccount

_IFSC = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")


@dataclass(frozen=True)
class AccountView:
    id: str
    member_id: str | None
    bank_name: str
    branch: str
    ifsc: str
    masked_number: str
    opened_on: date | None
    is_primary: bool
    passbook_checked: bool
    upi_address: str | None = None


def masked(last4: str) -> str:
    return f"XXXX{last4}"


def view(row: BankAccount) -> AccountView:
    return AccountView(row.id, row.member_id, row.bank_name, row.branch, row.ifsc, masked(row.number_last4),
                       row.opened_on, row.is_primary, row.passbook_checked, row.upi_address)


def _context(account_id: str) -> str:
    return f"bank_account:{account_id}"


def accounts_of(session: Session, group_id: str, member_id: str | None = None) -> list[BankAccount]:
    query = select(BankAccount).where(BankAccount.group_id == group_id,
                                      BankAccount.closed_at.is_(None))  # type: ignore[union-attr]
    query = query.where(BankAccount.member_id == member_id) if member_id else \
        query.where(BankAccount.member_id.is_(None))  # type: ignore[union-attr]
    return list(session.exec(query.order_by(BankAccount.created_at)).all())


def add_bank_account(session: Session, settings: Settings, group_id: str, *, bank_name: str, branch: str, ifsc: str,
                     number: str, added_by: str, member_id: str | None = None, opened_on: date | None = None,
                     passbook_checked: bool = False) -> BankAccount:
    """Add an account. The first one of the group (or of the member) becomes the primary."""
    clean_ifsc = "".join(ifsc.split()).upper()
    if not _IFSC.match(clean_ifsc):
        fail("ifsc_bad", "bank_ifsc_bad", 422)
    digits = "".join(number.split())
    if not digits.isdigit() or not 9 <= len(digits) <= 18:
        fail("account_number_bad", "bank_number_bad", 422)
    if opened_on is not None and opened_on > today():
        fail("profile_value", "profile_value", 422)
    bank, place = " ".join(bank_name.split())[:80], " ".join(branch.split())[:80]
    if not bank or not place:
        fail("profile_value", "profile_value", 422)
    existing = accounts_of(session, group_id, member_id)
    for row in existing:
        if row.ifsc == clean_ifsc and row.number_last4 == digits[-4:] and \
                open_field(settings, row.number_sealed, _context(row.id)).decode() == digits:
            fail("account_known", "bank_account_known", 409)
    account_id = new_id()
    row = BankAccount(id=account_id, group_id=group_id, member_id=member_id, bank_name=bank, branch=place,
                      ifsc=clean_ifsc, number_sealed=seal_field(settings, digits.encode(), _context(account_id)),
                      number_last4=digits[-4:], opened_on=opened_on, is_primary=not existing,
                      passbook_checked=passbook_checked, added_by=added_by)
    session.add(row)
    session.flush()
    return row


def set_primary_account(session: Session, account: BankAccount) -> BankAccount:
    """Make this the primary account of its owner (the group, or the member)."""
    if account.closed_at is not None:
        fail("account_closed", "bank_account_closed", 409)
    for other in accounts_of(session, account.group_id, account.member_id):
        if other.id != account.id and other.is_primary:
            other.is_primary = False
            session.add(other)
    session.flush()
    account.is_primary = True
    session.add(account)
    session.flush()
    return account


def full_number(settings: Settings, account: BankAccount) -> str:
    """The unmasked number, only for an export that must carry it (LokOS, the bank)."""
    return open_field(settings, account.number_sealed, _context(account.id)).decode()


_UPI = re.compile(r"^[A-Za-z0-9.\-_]{2,256}@[A-Za-z][A-Za-z0-9]{1,63}$")


def set_upi_address(session: Session, account: BankAccount, address: str | None) -> BankAccount:
    """The UPI address the bank gave this account (bank.upi_request pays into it), or None to remove it.
    Only a group account takes one: members pay the group, never a member's own account."""
    if account.closed_at is not None:
        fail("account_closed", "bank_account_closed", 409)
    if account.member_id is not None:
        fail("upi_group_only", "bank_upi_group_only", 422)
    clean = "".join((address or "").split())
    if clean and not _UPI.match(clean):
        fail("upi_address_bad", "bank_upi_address_bad", 422)
    account.upi_address = clean or None
    session.add(account)
    session.flush()
    return account
