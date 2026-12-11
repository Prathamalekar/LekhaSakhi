"""The group's own loans: from its VO (CIF, revolving fund), its CLF, or a bank (term loan or cash credit).

    record_group_borrowing ──read back, "haan"──▶ active (money in posts at once)
    repay_group_loan ──two office bearers──▶ posted (money out) ──all repaid──▶ closed

Money coming in posts after its "haan" (as meetings.group_transactions does); money going out is a
proposal (kind "group_loan_repayment"). A term loan has a schedule from its terms (`make_schedule`);
a cash credit has none: its interest is what the bank charges, said when it is paid.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date
from typing import Any

from sqlmodel import Session, select

from ..approvals.models import Proposal
from ..approvals.proposals import create_proposal, executor, payload_of
from ..core.errors import api_error, fail
from ..core.money import rupees
from ..core.phrases import Line, say
from ..core.time import now, today as today_
from ..ledger.accounts import BANK, BANK_LOAN, BORROWING, CASH, INTEREST_PAID, accounts_by_code
from ..ledger.dates import entry_day
from ..ledger.positions import balance_of
from ..ledger.postings import credit, debit, post
from ..meetings.models import Meeting
from ..meetings.states import clean_text, require_open
from .models import GroupLoan, GroupLoanPayment
from .schedule import FREQUENCIES, METHODS, Instalment, bucket, group_rate, half_up, make_schedule

PENDING, ACTIVE, CLOSED, CANCELLED = "pending", "active", "closed", "cancelled"
INSTITUTIONS = ("VO", "CLF", "Bank")
LOAN_TYPES = ("cif", "rf", "term", "cash_credit", "other")
CASH_CREDIT = "cash_credit"
MODES = ("cash", "bank")
REPAY = "group_loan_repayment"
SUBVENTION_RATE_BP = 700        # DAY-NRLM brings a prompt-paid SHG bank loan to 7% a year


def account_of(institution: str) -> str:
    return BANK_LOAN if institution == "Bank" else BORROWING[institution]


def _money(mode: str) -> str:
    return BANK if mode == "bank" else CASH


def _whole(value: Any, name: str) -> int:
    try:
        return rupees(value, name)
    except (TypeError, ValueError):
        fail("loan_terms", "loan_terms", 422)


def get_group_loan(session: Session, group_loan_id: str) -> GroupLoan:
    row = session.get(GroupLoan, group_loan_id)
    if row is None:
        raise api_error("unknown_group_loan", "group_loan_unknown", 404)
    return row


def record_group_borrowing(session: Session, meeting: Meeting, *, institution: str, loan_type: str, amount: int,
                           rate_bp_per_year: int, period_months: int, disbursed_on: date,
                           effective_on: date | None = None, moratorium_months: int = 0, method: str = "declining",
                           frequency: str = "monthly", lender_name: str = "", account_number: str = "",
                           fund_source: str = "", credit_limit: int = 0, drawing_power: int = 0,
                           renewal_on: date | None = None, mode: str = "bank", reference: str = "",
                           created_by: str) -> GroupLoan:
    """`record_group_borrowing`: LokOS "New Borrowings", saved pending to be read back."""
    require_open(meeting)
    if institution not in INSTITUTIONS or loan_type not in LOAN_TYPES or mode not in MODES:
        fail("loan_terms", "loan_terms", 422)
    amount, rate = _whole(amount, "amount"), _whole(rate_bp_per_year, "rate")
    credit_limit, drawing_power = _whole(credit_limit, "limit"), _whole(drawing_power, "drawing power")
    if amount == 0 or rate > 6000:
        fail("loan_terms", "loan_terms", 422)
    if isinstance(period_months, bool) or not isinstance(period_months, int) or not 1 <= period_months <= 240 \
            or isinstance(moratorium_months, bool) or not isinstance(moratorium_months, int) \
            or not 0 <= moratorium_months < period_months or method not in METHODS or frequency not in FREQUENCIES:
        fail("loan_terms", "loan_terms", 422)
    if loan_type == CASH_CREDIT and (not credit_limit or amount > min(credit_limit, drawing_power or credit_limit)):
        fail("cash_credit_limit", "group_loan_cc_limit", 422)
    digits = "".join(ch for ch in account_number if ch.isdigit())
    row = GroupLoan(group_id=meeting.group_id, meeting_id=meeting.id, institution=institution,
                    lender_name=clean_text(lender_name, 120), account_last4=digits[-4:], loan_type=loan_type,
                    fund_source=clean_text(fund_source, 60), effective_on=effective_on or disbursed_on,
                    disbursed_on=disbursed_on, amount=amount, rate_bp_per_year=rate, period_months=period_months,
                    moratorium_months=moratorium_months, method=method, frequency=frequency,
                    credit_limit=credit_limit, drawing_power=drawing_power, renewal_on=renewal_on, mode=mode,
                    reference=clean_text(reference, 40), created_by=created_by)
    session.add(row)
    session.flush()
    return row


def _percent(bp: int) -> Line:
    whole, part = divmod(bp, 100)
    text = f"{whole}.{part:02d}".rstrip("0").rstrip(".")
    return Line(text, text)


def read_back(row: GroupLoan) -> Line:
    from ..voice.readback import to_hindi_words

    what = say("group_loan_readback", institution=Line(row.institution, row.institution), amount=row.amount,
               rate=_percent(row.rate_bp_per_year),
               months=Line(to_hindi_words(row.period_months), str(row.period_months)))
    question = say("rb_question")
    return Line(f"{what.speak} {question.speak}", f"{what.show} {question.show}")


def confirm_group_borrowing(session: Session, row: GroupLoan, *, said: str, confirmed_by: str) -> GroupLoan:
    """After the read-back: "haan" posts the money in; "nahi" cancels."""
    from ..voice.parse.intents import NO, YES, yes_no

    if row.status != PENDING:
        fail("not_pending", "group_tx_not_pending", 409)
    require_open(session.get(Meeting, row.meeting_id))
    answer = yes_no(said)
    if answer == NO:
        row.status = CANCELLED
    elif answer != YES:
        fail("say_again", "turn_say_again", 422)
    else:
        entry = post(session, row.group_id, [debit(_money(row.mode), row.amount),
                                             credit(account_of(row.institution), row.amount)],
                     key=f"group_loan:{row.id}", kind="group_loan", created_by=confirmed_by,
                     narration=f"{row.institution} {row.loan_type} loan received", meeting_id=row.meeting_id)
        row.status, row.entry_id = ACTIVE, entry.id
    row.decided_at = now()
    session.add(row)
    session.flush()
    return row


# ---- What the group owes -----------------------------------------------------------------------

def schedule_of(row: GroupLoan) -> list[Instalment]:
    """The lender's schedule from the loan's terms; a cash credit has none."""
    if row.loan_type == CASH_CREDIT:
        return []
    return make_schedule(row.amount, group_rate(row.rate_bp_per_year), months=row.period_months,
                         starts_on=row.disbursed_on, method=row.method, frequency=row.frequency,
                         moratorium_months=row.moratorium_months)


def payments_of(session: Session, row: GroupLoan) -> list[GroupLoanPayment]:
    return list(session.exec(select(GroupLoanPayment).where(GroupLoanPayment.group_loan_id == row.id)
                             .order_by(GroupLoanPayment.created_at)).all())


@dataclass(frozen=True)
class GroupDue:
    group_loan_id: str
    institution: str
    lender_name: str
    loan_type: str
    outstanding: int
    interest_due: int
    principal_due: int
    overdue: int
    days_late: int
    bucket: str

    @property
    def total_due(self) -> int:
        return self.interest_due + self.principal_due


def due_on(session: Session, row: GroupLoan, day: date) -> GroupDue:
    """What is due on this loan by `day`: the schedule so far less what was paid, oldest first."""
    paid = payments_of(session, row)
    paid_principal = sum(p.principal for p in paid)
    paid_interest = sum(p.interest for p in paid)
    outstanding = row.amount - paid_principal
    plan = [i for i in schedule_of(row) if i.due_on <= day]
    interest_due = max(sum(i.interest for i in plan) - paid_interest, 0)
    principal_due = min(max(sum(i.principal for i in plan) - paid_principal, 0), outstanding)
    # The oldest instalment not covered by what was paid sets the days late.
    covered, late_from, overdue = paid_principal + paid_interest, None, 0
    for i in plan:
        if i.due_on >= day:
            break
        if covered >= i.total:
            covered -= i.total
            continue
        overdue += i.total - covered
        late_from = late_from or i.due_on
        covered = 0
    days = (day - late_from).days if late_from else 0
    return GroupDue(row.id, row.institution, row.lender_name, row.loan_type, outstanding, interest_due,
                    principal_due, overdue, days, bucket(days))


def borrowings_of(session: Session, meeting_id: str) -> list[GroupLoan]:
    """The group loans recorded in this meeting that came in ("haan" said), in order."""
    came_in = GroupLoan.status.in_((ACTIVE, CLOSED))  # type: ignore[attr-defined]
    return list(session.exec(select(GroupLoan).where(GroupLoan.meeting_id == meeting_id, came_in)
                             .order_by(GroupLoan.created_at, GroupLoan.id)).all())


def active_group_loans(session: Session, group_id: str) -> list[GroupLoan]:
    return list(session.exec(select(GroupLoan).where(GroupLoan.group_id == group_id, GroupLoan.status == ACTIVE)
                             .order_by(GroupLoan.disbursed_on, GroupLoan.created_at)).all())


def group_dues(session: Session, group_id: str, day: date) -> dict[str, Any]:
    """`group_dues`: the demand by lender on `day`, for the agenda."""
    loans = [due_on(session, row, day) for row in active_group_loans(session, group_id)]
    by_lender: dict[str, int] = {}
    for d in loans:
        by_lender[d.institution] = by_lender.get(d.institution, 0) + d.total_due
    return {"day": day.isoformat(), "loans": [{**asdict(d), "total_due": d.total_due} for d in loans],
            "by_lender": by_lender, "total": sum(by_lender.values())}


# ---- Paying it back ----------------------------------------------------------------------------

def _split(session: Session, row: GroupLoan, amount: int, interest: int | None, day: date) -> tuple[int, int]:
    """Interest first (the schedule's, or what the bank charged on a cash credit), then principal."""
    due = due_on(session, row, day)
    if interest is None:
        interest = min(amount, due.interest_due)
    if interest > amount:
        fail("bad_interest", "group_tx_interest", 422)
    principal = amount - interest
    if principal > due.outstanding:
        fail("group_loan_too_much", "group_loan_too_much", 409)
    return interest, principal


def _check_cash(session: Session, group_id: str, mode: str, amount: int) -> None:
    account = accounts_by_code(session, group_id).get(_money(mode))
    if amount > (balance_of(session, account) if account is not None else 0):
        fail("not_enough", "group_tx_not_enough", 409)


def repay_group_loan(session: Session, group_loan_id: str, *, amount: int, mode: str = "cash",
                     interest: int | None = None, reference: str = "", requested_by: str,
                     meeting_id: str | None, today: date) -> Proposal:
    """`repay_group_loan`: a proposal for two office bearers; the money moves when it executes."""
    row = get_group_loan(session, group_loan_id)
    if row.status != ACTIVE:
        fail("group_loan_not_active", "group_loan_not_active", 409)
    amount = _whole(amount, "amount")
    if amount == 0 or mode not in MODES:
        fail("loan_terms", "loan_terms", 422)
    if interest is not None:
        interest = _whole(interest, "interest")
    split_interest, principal = _split(session, row, amount, interest, today)
    _check_cash(session, row.group_id, mode, amount)
    return create_proposal(session, row.group_id, REPAY,
                           {"group_loan_id": row.id, "institution": row.institution, "amount": amount,
                            "interest": split_interest, "principal": principal, "mode": mode,
                            "reference": clean_text(reference, 40)},
                           requested_by=requested_by, meeting_id=meeting_id)


def _day_of(session: Session, p: Proposal) -> date:
    meeting = session.get(Meeting, p.meeting_id) if p.meeting_id else None
    return meeting.date if meeting is not None else today_()


@executor(REPAY)
def _repay(session: Session, p: Proposal) -> dict[str, Any]:
    data = payload_of(p)
    row = get_group_loan(session, data["group_loan_id"])
    if row.status != ACTIVE:
        fail("group_loan_not_active", "group_loan_not_active", 409)
    interest, principal = data["interest"], data["principal"]
    if principal > due_on(session, row, _day_of(session, p)).outstanding:
        fail("group_loan_too_much", "group_loan_too_much", 409)
    _check_cash(session, row.group_id, data["mode"], data["amount"])
    lines = []
    if principal:
        lines.append(debit(account_of(row.institution), principal))
    if interest:
        lines.append(debit(INTEREST_PAID, interest))
    lines.append(credit(_money(data["mode"]), data["amount"]))
    entry = post(session, row.group_id, lines, key=f"proposal:{p.id}", kind="group_loan_repayment",
                 created_by=p.requested_by, narration=f"{row.institution} loan repaid", meeting_id=p.meeting_id,
                 proposal_id=p.id)
    session.add(GroupLoanPayment(group_id=row.group_id, group_loan_id=row.id, proposal_id=p.id, entry_id=entry.id,
                                 principal=principal, interest=interest, mode=data["mode"],
                                 reference=data.get("reference", ""), paid_on=entry_day(entry.created_at)))
    session.flush()
    left = due_on(session, row, _day_of(session, p)).outstanding
    if left == 0:
        row.status = CLOSED
        session.add(row)
        session.flush()
    return {"group_loan_id": row.id, "entry_id": entry.id, "interest": interest, "principal": principal,
            "outstanding": left}


def describe_repayment(p: Proposal) -> Line:
    data = payload_of(p)
    return say("proposal_group_loan_repayment", institution=Line(data["institution"], data["institution"]),
               amount=data["amount"], interest=data["interest"])


# ---- Cash credit and subvention ----------------------------------------------------------------

def cash_credit_status(session: Session, group_loan_id: str, day: date) -> dict[str, Any]:
    """`cash_credit_status`: limit, drawing power, used, what may still be drawn, and renewal."""
    row = get_group_loan(session, group_loan_id)
    if row.loan_type != CASH_CREDIT:
        fail("not_cash_credit", "group_loan_not_cc", 409)
    used = due_on(session, row, day).outstanding
    ceiling = min(row.credit_limit, row.drawing_power or row.credit_limit)
    days = (row.renewal_on - day).days if row.renewal_on else None
    return {"group_loan_id": row.id, "limit": row.credit_limit, "drawing_power": row.drawing_power or row.credit_limit,
            "used": used, "available": max(ceiling - used, 0),
            "renewal_on": row.renewal_on.isoformat() if row.renewal_on else None, "days_to_renewal": days,
            "renewal_due": days is not None and days <= 30}


def subvention_estimate(session: Session, group_id: str, start: date, end: date) -> dict[str, Any]:
    """`subvention_estimate`: interest the mission may pay back on bank loans repaid on time, for
    interest above 7% a year. Labelled an estimate: the bank and the mission decide the real amount."""
    rows = []
    for row in session.exec(select(GroupLoan).where(GroupLoan.group_id == group_id, GroupLoan.institution == "Bank",
                                                    GroupLoan.status.in_((ACTIVE, CLOSED)))  # type: ignore[attr-defined]
                            .order_by(GroupLoan.disbursed_on)).all():
        paid = sum(p.interest for p in payments_of(session, row) if start <= p.paid_on <= end)
        prompt = due_on(session, row, end).overdue == 0
        rate = row.rate_bp_per_year
        estimate = half_up(paid * (rate - SUBVENTION_RATE_BP), rate) if prompt and rate > SUBVENTION_RATE_BP else 0
        rows.append({"group_loan_id": row.id, "lender_name": row.lender_name, "rate_bp_per_year": rate,
                     "interest_paid": paid, "prompt": prompt, "estimate": estimate})
    return {"label": "estimate", "start": start.isoformat(), "end": end.isoformat(), "loans": rows,
            "total": sum(r["estimate"] for r in rows),
            "note": say("subvention_note").show}


def borrowing_history(session: Session, group_id: str) -> dict[str, int]:
    """How many loans the group has taken, by lender and by kind ("Bank", "cif", "rf", ...), counting
    those repaid: the planner's next bank dose and fund readiness read it."""
    counts: dict[str, int] = {}
    for row in session.exec(select(GroupLoan).where(GroupLoan.group_id == group_id,
                                                     GroupLoan.status.in_(("active", "closed")))).all():
        for key in (row.institution, row.loan_type):
            counts[key] = counts.get(key, 0) + 1
    return counts
