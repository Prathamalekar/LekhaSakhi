"""`upi_request` and `match_upi_credit`: a member pays the group by UPI, straight into the SHG's
bank account, and the money counts only after she hears it and says "haan".

Only where the SHG's bank gives the account a UPI address (registry.set_upi_address). The link
is a standard UPI deep link the phone opens in any UPI app, or draws as a QR code:

    upi://pay?pa=<address>&pn=<group>&am=<amount>.00&cu=INR&tn=<note>&tr=<request id>

    open ──match_upi_credit(bank reference)──▶ heard ──her "haan"──▶ paid (posted)
                                                 └──"nahi"──▶ open again

The bank's row (from a statement or the passbook) is found by its reference and matched to the
open request of the same account and amount, the one the row names first. A savings payment
credits her compulsory savings; a repayment pays what her loans owe in order (overdue, then
interest, then principal) and anything beyond goes to her voluntary savings.
"""

from __future__ import annotations

from datetime import date
from urllib.parse import quote

from sqlmodel import Session, select

from ..core.errors import api_error, fail
from ..core.phrases import Line, say
from ..core.time import now, today
from ..ledger.accounts import INTEREST, VOLUNTARY, loan_code, savings_code
from ..ledger.engine import split_repayment
from ..ledger.positions import position_of
from ..ledger.postings import Line as LedgerLine, credit, debit, post
from ..models import Group, Member
from ..registry.bylaws import check_amount
from ..registry.models import BankAccount
from .models import BankStatementLine, UpiRequest
from .passbook_scan import HELD, OPEN
from .reconcile import MATCHED, close_tasks_for_line
from .transactions import ENTRY_KIND, group_account, posting_code

PURPOSES = ("savings", "repayment")
UPI_OPEN, HEARD, PAID = "open", "heard", "paid"


def _member(session: Session, group_id: str, member_id: str) -> Member:
    member = session.get(Member, member_id)
    if member is None or member.group_id != group_id or member.status != "active":
        raise api_error("unknown_member", "attendance_unknown_member", 422)
    return member


def _primary(session: Session, group_id: str) -> BankAccount:
    from ..registry.bank_accounts import accounts_of

    account = next((a for a in accounts_of(session, group_id) if a.is_primary), None)
    if account is None:
        raise api_error("unknown_account", "bank_account_unknown", 404)
    return account


def upi_link(account: BankAccount, group: Group, request: UpiRequest) -> str:
    def q(value: str) -> str:
        return quote(value, safe="")
    return (f"upi://pay?pa={q(account.upi_address or '')}&pn={q(group.name[:50])}&am={request.amount}.00&cu=INR"
            f"&tn={q('Lekha Sakhi ' + request.purpose)}&tr={request.id}")


def upi_request(session: Session, group_id: str, member_id: str, amount: int, *, purpose: str, created_by: str,
                account_id: str | None = None) -> tuple[UpiRequest, str]:
    """`upi_request`: a UPI link for her payment into the SHG's account (the primary one by default)."""
    check_amount(session, group_id, amount, day=today())
    if amount == 0:
        fail("zero_amount", "group_tx_amount", 422)
    if purpose not in PURPOSES:
        fail("upi_purpose", "bank_upi_purpose", 422)
    member = _member(session, group_id, member_id)
    account = group_account(session, group_id, account_id) if account_id else _primary(session, group_id)
    if not account.upi_address:
        fail("upi_not_given", "bank_upi_none", 409)
    if purpose == "repayment" and position_of(session, group_id, member.id).loan == 0:
        fail("no_loan", "bank_upi_no_loan", 409)
    row = UpiRequest(group_id=group_id, bank_account_id=account.id, member_id=member.id, amount=amount,
                     purpose=purpose, created_by=created_by)
    session.add(row)
    session.flush()
    return row, upi_link(account, session.get(Group, group_id), row)


def _split_lines(session: Session, row: UpiRequest, day: date) -> list[LedgerLine]:
    """Where her money goes in the books: savings, or her loans in order and the rest to savings."""
    if row.purpose == "savings":
        return [credit(savings_code(row.member_id), row.amount)]
    from ..loans.repayment import owed_for
    from ..registry.bylaws import bylaws_on

    rules = bylaws_on(session, row.group_id, day).rules
    loan = position_of(session, row.group_id, row.member_id).loan
    split = split_repayment(row.amount, loan, rules.loan_interest_percent_per_month, rules.meetings_per_month,
                            owed=owed_for(session, row.group_id, row.member_id, day))
    parts = [(INTEREST, split.interest), (loan_code(row.member_id), split.principal),
             (savings_code(row.member_id, VOLUNTARY), split.excess)]
    return [credit(code, amount) for code, amount in parts if amount]


def read_back(session: Session, row: UpiRequest, day: date) -> Line:
    from ..meetings.turns import name_of

    member = session.get(Member, row.member_id)
    name = name_of(member)
    if row.purpose == "savings":
        what = say("upi_credit_savings", name=name, amount=row.amount)
    else:
        parts = {line.account: line.credit for line in _split_lines(session, row, day)}
        what = say("upi_credit_repayment", name=name, amount=row.amount, interest=parts.get(INTEREST, 0),
                   principal=parts.get(loan_code(row.member_id), 0))
    question = say("rb_question")
    return Line(f"{what.speak} {question.speak}", f"{what.show} {question.show}")


def match_upi_credit(session: Session, group_id: str, reference: str) -> tuple[UpiRequest, BankStatementLine]:
    """`match_upi_credit`: the bank's credit with this reference, matched to the open request of the
    same account and amount. Nothing counts yet: she hears it first."""
    ref = "".join((reference or "").split()).upper()
    if len(ref) < 6:
        fail("upi_credit_unknown", "bank_upi_credit_unknown", 404)
    lines = session.exec(select(BankStatementLine).where(
        BankStatementLine.group_id == group_id, BankStatementLine.status == OPEN,
        BankStatementLine.direction == "in")).all()
    line = next((l for l in lines if l.reference.upper() == ref), None) or \
        next((l for l in lines if ref in l.narration.upper().replace(" ", "")), None)
    if line is None:
        raise api_error("upi_credit_unknown", "bank_upi_credit_unknown", 404)
    waiting = list(session.exec(select(UpiRequest).where(
        UpiRequest.bank_account_id == line.bank_account_id, UpiRequest.status == UPI_OPEN,
        UpiRequest.amount == line.amount).order_by(UpiRequest.id)).all())
    named = [r for r in waiting if r.id in line.narration.upper().replace(" ", "")]
    if not waiting:
        fail("upi_no_request", "bank_upi_no_request", 404)
    if not named and len(waiting) > 1:
        fail("upi_ambiguous", "bank_upi_ambiguous", 409)
    row = (named or waiting)[0]
    row.status, row.statement_line_id = HEARD, line.id
    line.status = HELD
    session.add(row)
    session.add(line)
    session.flush()
    return row, line


def confirm_upi_credit(session: Session, row: UpiRequest, *, said: str, confirmed_by: str, day: date) -> UpiRequest:
    """Her answer: "haan" posts the money to her savings or her loan; "nahi" puts it back, unmatched."""
    from ..voice.parse.intents import NO, YES, yes_no

    if row.status != HEARD or not row.statement_line_id:
        fail("not_pending", "group_tx_not_pending", 409)
    line = session.get(BankStatementLine, row.statement_line_id)
    answer = yes_no(said)
    if answer == NO:
        row.status, row.statement_line_id = UPI_OPEN, None
        line.status = OPEN
    elif answer != YES:
        fail("say_again", "turn_say_again", 422)
    else:
        account = group_account(session, row.group_id, row.bank_account_id)
        lines = [debit(posting_code(account), row.amount), *_split_lines(session, row, day)]
        entry = post(session, row.group_id, lines, key=f"upi:{row.id}", kind=ENTRY_KIND, created_by=confirmed_by,
                     narration=f"upi_{row.purpose}", member_id=row.member_id)
        row.status, row.entry_id, row.paid_at = PAID, entry.id, now()
        line.status, line.entry_id, line.matched_at = MATCHED, entry.id, now()
        close_tasks_for_line(session, line, by=confirmed_by, note="upi payment heard")
        if row.purpose == "repayment":
            from ..loans.repayment import refresh_status
            refresh_status(session, row.group_id, row.member_id, day)
    session.add(row)
    session.add(line)
    session.flush()
    return row


def requests_of(session: Session, group_id: str, member_id: str | None = None) -> list[UpiRequest]:
    query = select(UpiRequest).where(UpiRequest.group_id == group_id)
    if member_id:
        query = query.where(UpiRequest.member_id == member_id)
    return list(session.exec(query.order_by(UpiRequest.id)).all())
