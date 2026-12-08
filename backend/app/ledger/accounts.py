"""The chart of accounts. Every group has a few group accounts; every member has her own.

    cash                         asset      the cash box (counted at every meeting)
    bank                         asset      the group's bank accounts, one account until the bank module
    income:interest              income     interest paid on members' loans
    income:fine                  income     fines
    income:other                 income     other receipts (meetings.group_transactions)
    equity:earnings              equity     interest and fines earned before the group used the app
    equity:grants                equity     funds, grants and advances received (revolving fund and the like)
    expense:general              expense    the group's expenses
    expense:interest             expense    interest the group pays on its own loans
    borrowing:vo, borrowing:clf  liability  what the group owes its VO or CLF (recorded by the loans module)
    savings:compulsory:<member>  liability  what the group owes her: her savings
    loan:<member>                asset      what she owes the group: her loan principal
"""

from __future__ import annotations

from sqlmodel import Session, select

from .models import ASSET, EQUITY, EXPENSE, INCOME, LIABILITY, Account

CASH, INTEREST, FINE, EARNINGS = "cash", "income:interest", "income:fine", "equity:earnings"
BANK, OTHER_INCOME, GRANTS = "bank", "income:other", "equity:grants"
EXPENSES, INTEREST_PAID = "expense:general", "expense:interest"
BORROWING = {"VO": "borrowing:vo", "CLF": "borrowing:clf"}
COMPULSORY = "compulsory"
GROUP_ACCOUNTS = (
    (CASH, ASSET, "cash", "Cash box"),
    (BANK, ASSET, "bank", "Bank"),
    (INTEREST, INCOME, "interest_income", "Interest on loans"),
    (FINE, INCOME, "fine_income", "Fines"),
    (OTHER_INCOME, INCOME, "other_income", "Other receipts"),
    (EARNINGS, EQUITY, "earnings", "Earnings brought forward"),
    (GRANTS, EQUITY, "grants", "Funds and grants received"),
    (EXPENSES, EXPENSE, "expense", "Expenses"),
    (INTEREST_PAID, EXPENSE, "interest_paid", "Interest paid on group loans"),
    (BORROWING["VO"], LIABILITY, "borrowing", "Loan from the VO"),
    (BORROWING["CLF"], LIABILITY, "borrowing", "Loan from the CLF"),
)


def savings_code(member_id: str, savings_type: str = COMPULSORY) -> str:
    return f"savings:{savings_type}:{member_id}"


def loan_code(member_id: str) -> str:
    return f"loan:{member_id}"


def accounts_by_code(session: Session, group_id: str) -> dict[str, Account]:
    return {a.code: a for a in session.exec(select(Account).where(Account.group_id == group_id)).all()}


def open_member_accounts(session: Session, group_id: str, member_id: str,
                         existing: dict[str, Account] | None = None) -> None:
    existing = accounts_by_code(session, group_id) if existing is None else existing
    for code, kind, head, name, savings_type in (
            (savings_code(member_id), LIABILITY, "savings", "Savings", COMPULSORY),
            (loan_code(member_id), ASSET, "loan", "Loan", None)):
        if code not in existing:
            account = Account(group_id=group_id, code=code, kind=kind, head=head, member_id=member_id,
                              savings_type=savings_type, name=name)
            session.add(account)
            existing[code] = account


def open_accounts(session: Session, group_id: str) -> dict[str, Account]:
    """Create the group's own accounts, if missing. Safe to call again. A member's accounts open
    with her first posting (`ensure_accounts`), so a member added by mistake can still be removed."""
    existing = accounts_by_code(session, group_id)
    for code, kind, head, name in GROUP_ACCOUNTS:
        if code not in existing:
            existing[code] = Account(group_id=group_id, code=code, kind=kind, head=head, name=name)
            session.add(existing[code])
    session.flush()
    return existing


def member_of_code(code: str) -> str | None:
    """The member a member account's code names: savings:<type>:<member> or loan:<member>."""
    parts = code.split(":")
    if parts[0] == "savings" and len(parts) == 3:
        return parts[2]
    if parts[0] == "loan" and len(parts) == 2:
        return parts[1]
    return None


def ensure_accounts(session: Session, group_id: str, codes: list[str]) -> dict[str, Account]:
    """The group's accounts, after opening any of these codes that are a member's and still missing."""
    from ..models import Member

    existing = open_accounts(session, group_id)
    for code in codes:
        member_id = member_of_code(code)
        if code not in existing and member_id is not None:
            member = session.get(Member, member_id)
            if member is None or member.group_id != group_id:
                raise ValueError(f"no member {member_id!r} in this group")
            open_member_accounts(session, group_id, member_id, existing)
    session.flush()
    return existing
