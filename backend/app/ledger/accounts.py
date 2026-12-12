"""The chart of accounts (`open_accounts`). Every group has its group accounts; every member has her own.

    cash                         asset      the cash box (counted at every meeting)
    bank                         asset      the group's bank, until the bank module says which account
    bank:<bank account id>       asset      each of the group's bank accounts in the registry
    investment                   asset      fixed deposits and other investments
    income:interest              income     interest paid on members' loans
    income:fine                  income     fines
    income:other                 income     other receipts (meetings.group_transactions)
    income:bank_interest         income     interest the bank paid on the group's accounts (bank)
    equity:earnings              equity     interest and fines earned before the group used the app
    equity:grants                equity     funds, grants and advances received
    equity:revolving_fund        equity     the revolving fund from the VO or the mission
    equity:surplus               equity     surplus carried forward: each year's income less expenses, at year end
    expense:general              expense    the group's expenses
    expense:interest             expense    interest the group pays on its own loans
    expense:bank_charges         expense    charges the bank took from the group's accounts (bank)
    expense:written_off          expense    members' loan principal written off (loans.changes.write_off)
    borrowing:vo, borrowing:clf  liability  what the group owes its VO (CIF) or CLF
    borrowing:bank               liability  what the group owes its bank (term loan or cash credit)
    lent:<group>                 asset      what a group this one lends to owes it: a VO's CIF to its SHG
                                            (federation), opened by `open_lent_account`
    savings:<type>:<member>      liability  what the group owes her: her savings, compulsory and voluntary
    loan:<member>                asset      what she owes the group: her loan principal, all her loans
                                            together (the loans module says which loan each rupee is)
    dividend:<member>            liability  her share of the surplus, declared and not yet paid
"""

from __future__ import annotations

import re

from sqlmodel import Session, select

from .models import ASSET, EQUITY, EXPENSE, INCOME, LIABILITY, Account

CASH, INTEREST, FINE, EARNINGS = "cash", "income:interest", "income:fine", "equity:earnings"
BANK, OTHER_INCOME, GRANTS = "bank", "income:other", "equity:grants"
EXPENSES, INTEREST_PAID, WRITE_OFF = "expense:general", "expense:interest", "expense:written_off"
BANK_INTEREST, BANK_CHARGES = "income:bank_interest", "expense:bank_charges"
REVOLVING_FUND, SURPLUS, INVESTMENT = "equity:revolving_fund", "equity:surplus", "investment"
BORROWING = {"VO": "borrowing:vo", "CLF": "borrowing:clf"}
BANK_LOAN = "borrowing:bank"
COMPULSORY, VOLUNTARY = "compulsory", "voluntary"
SAVINGS_TYPES = (COMPULSORY, VOLUNTARY)
_SAVINGS_TYPE = re.compile(r"^[a-z][a-z_]{1,29}$")   # the same rule as the cut-off sheet's types
LIQUID_HEADS = ("cash", "bank")           # money in hand: the cash box and the bank
GROUP_ACCOUNTS = (
    (CASH, ASSET, "cash", "Cash box"),
    (BANK, ASSET, "bank", "Bank"),
    (INTEREST, INCOME, "interest_income", "Interest on loans"),
    (FINE, INCOME, "fine_income", "Fines"),
    (OTHER_INCOME, INCOME, "other_income", "Other receipts"),
    (BANK_INTEREST, INCOME, "bank_interest", "Interest from the bank"),
    (EARNINGS, EQUITY, "earnings", "Earnings brought forward"),
    (GRANTS, EQUITY, "grants", "Funds and grants received"),
    (EXPENSES, EXPENSE, "expense", "Expenses"),
    (INTEREST_PAID, EXPENSE, "interest_paid", "Interest paid on group loans"),
    (WRITE_OFF, EXPENSE, "write_off", "Loans written off"),
    (BANK_CHARGES, EXPENSE, "bank_charges", "Bank charges"),
    (BORROWING["VO"], LIABILITY, "borrowing", "Loan from the VO"),
    (BORROWING["CLF"], LIABILITY, "borrowing", "Loan from the CLF"),
    (BANK_LOAN, LIABILITY, "borrowing", "Loan from the bank"),
    (REVOLVING_FUND, EQUITY, "revolving_fund", "Revolving fund"),
    (SURPLUS, EQUITY, "surplus", "Surplus carried forward"),
    (INVESTMENT, ASSET, "investment", "Investments"),
)


def savings_code(member_id: str, savings_type: str = COMPULSORY) -> str:
    return f"savings:{savings_type}:{member_id}"


def loan_code(member_id: str) -> str:
    return f"loan:{member_id}"


def dividend_code(member_id: str) -> str:
    return f"dividend:{member_id}"


def bank_code(bank_account_id: str) -> str:
    return f"bank:{bank_account_id}"


def lent_code(borrower_group_id: str) -> str:
    return f"lent:{borrower_group_id}"


def accounts_by_code(session: Session, group_id: str) -> dict[str, Account]:
    return {a.code: a for a in session.exec(select(Account).where(Account.group_id == group_id)).all()}


def open_member_accounts(session: Session, group_id: str, member_id: str,
                         existing: dict[str, Account] | None = None) -> None:
    existing = accounts_by_code(session, group_id) if existing is None else existing
    for code, kind, head, name, savings_type in (
            (savings_code(member_id), LIABILITY, "savings", "Savings", COMPULSORY),
            (savings_code(member_id, VOLUNTARY), LIABILITY, "savings", "Voluntary savings", VOLUNTARY),
            (loan_code(member_id), ASSET, "loan", "Loan", None),
            (dividend_code(member_id), LIABILITY, "dividend_payable", "Dividend payable", None)):
        if code not in existing:
            account = Account(group_id=group_id, code=code, kind=kind, head=head, member_id=member_id,
                              savings_type=savings_type, name=name)
            session.add(account)
            existing[code] = account


def open_accounts(session: Session, group_id: str) -> dict[str, Account]:
    """`open_accounts`: create the group's own accounts, and one for each of its bank accounts in the
    registry, if missing. Safe to call again. A member's accounts (savings by type, loan, dividend)
    open with her first posting (`ensure_accounts`), so a member added by mistake can still be removed."""
    from ..registry.bank_accounts import accounts_of

    existing = accounts_by_code(session, group_id)
    wanted = list(GROUP_ACCOUNTS) + [
        (bank_code(b.id), ASSET, "bank", f"Bank {b.bank_name} XXXX{b.number_last4}".strip())
        for b in accounts_of(session, group_id)]
    for code, kind, head, name in wanted:
        if code not in existing:
            existing[code] = Account(group_id=group_id, code=code, kind=kind, head=head, name=name[:120])
            session.add(existing[code])
    session.flush()
    return existing


def member_of_code(code: str) -> str | None:
    """The member a member account's code names: savings:<type>:<member>, loan:<member> or dividend:<member>."""
    parts = code.split(":")
    if parts[0] == "savings" and len(parts) == 3:
        return parts[2]
    if parts[0] in ("loan", "dividend") and len(parts) == 2:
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
        parts = code.split(":")
        if code not in existing and member_id is not None and parts[0] == "savings" and _SAVINGS_TYPE.match(parts[1]):
            # A state's own savings type, such as health or food-security savings (registry cut-off sheet).
            existing[code] = Account(group_id=group_id, code=code, kind=LIABILITY, head="savings",
                                     member_id=member_id, savings_type=parts[1],
                                     name=parts[1].replace("_", " ").capitalize()[:120])
            session.add(existing[code])
    session.flush()
    return existing


def open_lent_account(session: Session, group_id: str, borrower) -> Account:
    """The account for what `borrower` (a registry Group directly under this group) owes it."""
    if borrower.parent_id != group_id:
        raise ValueError("the borrower is not a group under this one")
    existing = accounts_by_code(session, group_id)
    code = lent_code(borrower.id)
    if code not in existing:
        existing[code] = Account(group_id=group_id, code=code, kind=ASSET, head="lent",
                                 name=f"Lent to {borrower.name}"[:120])
        session.add(existing[code])
        session.flush()
    return existing[code]
