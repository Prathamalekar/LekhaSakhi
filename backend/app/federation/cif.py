"""The community investment fund: a VO lends to its SHG (`request_cif`, `approve_cif`,
`disburse_cif`, `collect_cif`).

The SHG asks (its office bearers or bookkeeper, from its own phones). The VO decides: no, with a
reason, or a proposal its own office bearers sign under the same quorum rules as an SHG's loan
(kind "cif_loan"); when it executes, the money leaves the VO's bank in its books (`disburse_cif`).
The SHG records the money coming in at its own meeting, with its own "haan" (loans.group_loans).
A repayment the VO receives is read back and posted after the VO's "haan" (`collect_cif`).
`cif_dues`: the monthly schedule (equal principal, interest on what is left) from the day it was
lent, what has been paid, the next instalment and what is late.
Every function here runs in the federation's session (federation.scope).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlmodel import Session, select

from ..approvals.models import APPROVED, EXECUTED, WAITING, Proposal
from ..approvals.proposals import create_proposal, executor, payload_of
from ..core.errors import api_error, fail
from ..core.money import rupees
from ..core.phrases import Line, count_line, say
from ..core.time import now, today as today_
from ..ledger.accounts import BANK, CASH, INTEREST, accounts_by_code, lent_code, open_lent_account
from ..ledger.positions import balance_of
from ..ledger.postings import credit, debit, post
from ..loans.schedule import Instalment, group_rate, make_schedule
from ..meetings.states import clean_text
from ..models import Group
from .models import ACTIVE, CANCELLED, CLOSED, DECLINED, PENDING, POSTED, PROPOSED, REQUESTED, CifLoan, CifPayment

KIND = "cif_loan"
MODES = ("cash", "bank")
MAX_MONTHS = 60
MAX_RATE_BP = 2400          # 24% a year: a VO's CIF is cheaper than this everywhere


def _whole(value: Any) -> int:
    try:
        return rupees(value)
    except (TypeError, ValueError):
        raise api_error("loan_terms", "loan_terms", 422) from None


def _name(group: Group | None) -> Line:
    name = group.name if group is not None else ""
    return Line(name, name)


def get_cif(session: Session, cif_id: str) -> CifLoan:
    row = session.get(CifLoan, cif_id)
    if row is None:
        raise api_error("unknown_cif", "cif_unknown", 404)
    return row


def request_cif(session: Session, shg: Group, *, amount: int, period_months: int, purpose: str,
                requested_by: str) -> CifLoan:
    """`request_cif`: the SHG asks its VO. Only an SHG with a VO above it may ask."""
    if shg.kind != "shg" or not shg.parent_id:
        fail("no_vo", "cif_no_vo", 409)
    amount = _whole(amount)
    if amount == 0 or isinstance(period_months, bool) or not isinstance(period_months, int) \
            or not 1 <= period_months <= MAX_MONTHS:
        fail("loan_terms", "loan_terms", 422)
    row = CifLoan(group_id=shg.parent_id, shg_id=shg.id, amount=amount, period_months=period_months,
                  purpose=clean_text(purpose, 120), requested_by=requested_by)
    session.add(row)
    session.flush()
    return row


def cifs_of(session: Session, *, vo_id: str | None = None, shg_id: str | None = None) -> list[CifLoan]:
    query = select(CifLoan)
    if vo_id is not None:
        query = query.where(CifLoan.group_id == vo_id)
    if shg_id is not None:
        query = query.where(CifLoan.shg_id == shg_id)
    return list(session.exec(query.order_by(CifLoan.created_at.desc(), CifLoan.id)).all())  # type: ignore[attr-defined]


def _decidable(session: Session, row: CifLoan) -> None:
    """A request the VO may still decide: never decided, or its last proposal ended unsigned."""
    if row.status == REQUESTED:
        return
    if row.status == PROPOSED and row.proposal_id:
        proposal = session.get(Proposal, row.proposal_id)
        if proposal is not None and proposal.status not in (WAITING, APPROVED, EXECUTED):
            return
    fail("cif_decided", "cif_decided", 409)


def decline_cif(session: Session, row: CifLoan, *, reason: str) -> CifLoan:
    """The VO says no, with a reason the SHG hears."""
    _decidable(session, row)
    reason = clean_text(reason, 200)
    if not reason:
        fail("reason_required", "cif_reason_required", 422)
    row.status, row.reason, row.decided_at = DECLINED, reason, now()
    session.add(row)
    session.flush()
    return row


def _money(mode: str) -> str:
    return CASH if mode == "cash" else BANK


def _has(session: Session, vo_id: str, mode: str, amount: int) -> None:
    account = accounts_by_code(session, vo_id).get(_money(mode))
    if amount > (balance_of(session, account) if account is not None else 0):
        fail("not_enough", "cif_not_enough", 409)


def approve_cif(session: Session, row: CifLoan, *, rate_bp_per_year: int, requested_by: str) -> Proposal:
    """`approve_cif`: a proposal the VO's office bearers sign on their own phones. The money moves
    when it executes (`disburse_cif`)."""
    _decidable(session, row)
    rate = _whole(rate_bp_per_year)
    if rate > MAX_RATE_BP:
        fail("loan_terms", "loan_terms", 422)
    shg = session.get(Group, row.shg_id)
    if shg is None or shg.parent_id != row.group_id:
        fail("cif_not_under", "cif_not_under", 409)
    _has(session, row.group_id, "bank", row.amount)
    open_lent_account(session, row.group_id, shg)
    proposal = create_proposal(session, row.group_id, KIND,
                               {"cif_id": row.id, "shg_id": shg.id, "shg_name": shg.name, "amount": row.amount,
                                "rate_bp_per_year": rate, "period_months": row.period_months},
                               requested_by=requested_by)
    row.status, row.rate_bp_per_year, row.proposal_id = PROPOSED, rate, proposal.id
    session.add(row)
    session.flush()
    return proposal


@executor(KIND)
def disburse_cif(session: Session, p: Proposal) -> dict[str, Any]:
    """`disburse_cif`: the approved CIF leaves the VO's bank, in the VO's books."""
    data = payload_of(p)
    row = get_cif(session, data["cif_id"])
    if row.status != PROPOSED or row.proposal_id != p.id:
        fail("cif_decided", "cif_decided", 409)
    _has(session, row.group_id, "bank", row.amount)
    entry = post(session, row.group_id, [debit(lent_code(row.shg_id), row.amount), credit(BANK, row.amount)],
                 key=f"proposal:{p.id}", kind=KIND, created_by=p.requested_by,
                 narration=f"CIF lent to {data['shg_name']}"[:200], proposal_id=p.id)
    row.status, row.entry_id, row.disbursed_on, row.decided_at = ACTIVE, entry.id, today_(), now()
    session.add(row)
    session.flush()
    return {"cif_id": row.id, "entry_id": entry.id, "amount": row.amount}


def describe(session: Session, p: Proposal) -> Line:
    data = payload_of(p)
    return say("proposal_cif_loan", shg=Line(data["shg_name"], data["shg_name"]), amount=data["amount"],
               rate=_percent(data["rate_bp_per_year"]), months=_months(data["period_months"]))


def _percent(bp: int) -> Line:
    whole, part = divmod(bp, 100)
    text = f"{whole}.{part:02d}".rstrip("0").rstrip(".")
    return Line(text, text)


def _months(n: int) -> Line:
    from ..voice.readback import to_words

    return Line(to_words(n), str(n))


def outstanding(session: Session, vo_id: str, shg_id: str) -> int:
    """What the SHG still owes the VO in CIF principal, from the VO's books."""
    account = accounts_by_code(session, vo_id).get(lent_code(shg_id))
    return balance_of(session, account) if account is not None else 0


def collect_cif(session: Session, row: CifLoan, *, principal: int, interest: int, mode: str = "bank",
                paid_on: date, created_by: str) -> CifPayment:
    """`collect_cif`: the SHG paid the VO back. Saved pending, read back, posted after the VO's "haan"."""
    if row.status != ACTIVE:
        fail("cif_not_active", "cif_not_active", 409)
    principal, interest = _whole(principal), _whole(interest)
    if principal + interest == 0 or mode not in MODES:
        fail("loan_terms", "loan_terms", 422)
    if principal > outstanding(session, row.group_id, row.shg_id):
        fail("cif_too_much", "cif_too_much", 409)
    payment = CifPayment(group_id=row.group_id, shg_id=row.shg_id, cif_id=row.id, principal=principal,
                         interest=interest, mode=mode, paid_on=paid_on, created_by=created_by)
    session.add(payment)
    session.flush()
    return payment


def payment_read_back(session: Session, payment: CifPayment) -> Line:
    what = say("cif_payment_readback", shg=_name(session.get(Group, payment.shg_id)),
               principal=payment.principal, interest=payment.interest)
    question = say("rb_question")
    return Line(f"{what.speak} {question.speak}", f"{what.show} {question.show}")


def get_payment(session: Session, payment_id: str) -> CifPayment:
    row = session.get(CifPayment, payment_id)
    if row is None:
        raise api_error("unknown_cif", "cif_unknown", 404)
    return row


def answer_payment(session: Session, payment: CifPayment, *, said: str, confirmed_by: str) -> CifPayment:
    """After the read-back: "haan" posts the money in the VO's books; "nahi" cancels it."""
    from ..voice.parse.intents import NO, YES, yes_no

    if payment.status != PENDING:
        fail("not_pending", "group_tx_not_pending", 409)
    answer = yes_no(said)
    if answer == NO:
        payment.status = CANCELLED
    elif answer != YES:
        fail("say_again", "turn_say_again", 422)
    else:
        if payment.principal > outstanding(session, payment.group_id, payment.shg_id):
            fail("cif_too_much", "cif_too_much", 409)
        lines = [debit(_money(payment.mode), payment.principal + payment.interest)]
        if payment.principal:
            lines.append(credit(lent_code(payment.shg_id), payment.principal))
        if payment.interest:
            lines.append(credit(INTEREST, payment.interest))
        entry = post(session, payment.group_id, lines, key=f"cif_payment:{payment.id}", kind="cif_repayment",
                     created_by=confirmed_by, narration="CIF repaid")
        payment.status, payment.entry_id = POSTED, entry.id
        if outstanding(session, payment.group_id, payment.shg_id) == 0:
            for loan in cifs_of(session, vo_id=payment.group_id, shg_id=payment.shg_id):
                if loan.status == ACTIVE:
                    loan.status = CLOSED
                    session.add(loan)
    session.add(payment)
    session.flush()
    return payment


def cif_line(session: Session, row: CifLoan, *, vo_view: bool = True) -> Line:
    """Where a CIF request stands, said to the VO, or to the SHG (`vo_view` False: the SHG cannot
    read the VO's books, so it hears what it received, and its own books say what it owes)."""
    shg = _name(session.get(Group, row.shg_id))
    if row.status == DECLINED:
        return say("cif_line_declined", shg=shg, amount=row.amount, reason=Line(row.reason, row.reason))
    if row.status == ACTIVE and not vo_view:
        return say("cif_line_given", shg=shg, amount=row.amount)
    if row.status == ACTIVE:
        return say("cif_line_active", shg=shg, amount=row.amount,
                   left=outstanding(session, row.group_id, row.shg_id))
    return say(f"cif_line_{row.status}", shg=shg, amount=row.amount)


@dataclass(frozen=True)
class CifDues:
    schedule: list[Instalment]
    paid: int                       # principal and interest the VO has posted for this loan
    next_due: Instalment | None     # the first instalment not yet paid in full
    late: int                       # due before the day and not paid
    days_late: int                  # since the oldest instalment not paid in full, when it is due


def cif_dues(session: Session, row: CifLoan, day: date) -> CifDues | None:
    """`cif_dues`: the loan's schedule and where the SHG stands on it; payments cover the oldest
    instalment first. None while the loan is not active."""
    if row.status != ACTIVE or row.disbursed_on is None:
        return None
    schedule = make_schedule(row.amount, group_rate(row.rate_bp_per_year), months=row.period_months,
                             starts_on=row.disbursed_on)
    posted = session.exec(select(CifPayment).where(CifPayment.cif_id == row.id, CifPayment.status == POSTED)).all()
    paid = sum(x.principal + x.interest for x in posted)
    running, next_due, late, days = 0, None, 0, 0
    for item in schedule:
        running += item.total
        if running <= paid:
            continue
        next_due = next_due or item
        if item.due_on < day:
            late += min(item.total, running - paid)
            days = days or (day - item.due_on).days
    return CifDues(schedule, paid, next_due, late, days)


def dues_line(dues: CifDues) -> Line | None:
    """The next instalment, and what is late, in words."""
    from ..voice.readback import date_line

    parts = []
    if dues.late:
        parts.append(say("cif_late", amount=dues.late, days=count_line(dues.days_late)))
    if dues.next_due:
        parts.append(say("cif_next_due", amount=dues.next_due.total, date=date_line(dues.next_due.due_on)))
    if not parts:
        return None
    return Line(" ".join(x.speak for x in parts), " ".join(x.show for x in parts))
