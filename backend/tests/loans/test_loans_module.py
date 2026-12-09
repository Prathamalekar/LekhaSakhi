"""The loans module's table (state 7): schedules that sum to the rupee, a loan from request to
closure only through approved proposals, the repayment order, overdue buckets, reschedule,
write-off, opening balances, and the group's own loans. Entries are dated by when they were posted,
so the tests set the clock per meeting.
"""

from __future__ import annotations

from datetime import date, datetime, time

import pytest
from hypothesis import given, strategies as st
from sqlmodel import select

import app.ledger.postings as postings_module
from app.approvals.models import APPROVED, EXECUTED
from app.approvals.proposals import describe, execute
from app.core.database import SYSTEM, make_engine, scoped_session
from app.core.errors import ApiError
from app.core.ids import new_id
from app.core.time import zone
from app.ledger.accounts import BORROWING, CASH, GRANTS, INTEREST_PAID, WRITE_OFF, accounts_by_code, loan_code
from app.ledger.engine import CONFIRMED, INTEREST, PRINCIPAL, Entry, split_repayment as engine_split
from app.ledger.positions import balance_of, position_of, trial_balance
from app.ledger.postings import OPENING, TURN, credit, debit, member_opening_lines, post, turn_lines
from app.loans.changes import propose_reschedule, propose_write_off
from app.loans.disburse import propose_disbursement
from app.loans.group_loans import (cash_credit_status, confirm_group_borrowing, group_dues, read_back as group_line,
                                   record_group_borrowing, repay_group_loan, subvention_estimate)
from app.loans.models import GroupLoanPayment, Loan, LoanSchedule
from app.loans.products import list_products
from app.loans.repayment import (close_loan, member_loans, member_overdue, overdue_of, owed_now, refresh_status,
                                 split_repayment)
from app.loans.requests import (appraise, confirm_request, credit_plan, read_back, record_group_decision,
                                request_loan)
from app.loans.schedule import bucket, group_rate, half_up, make_schedule, member_rate
from app.models import Group, Meeting, Member
from app.registry.bylaws import set_bylaws

D0 = date(2026, 3, 20)
D1 = date(2026, 4, 5)
DUE = [date(2026, m, 5) for m in range(5, 13)]      # 5 May ... 5 December


@pytest.fixture
def engine(fresh_db):
    engine = make_engine(fresh_db)
    yield engine
    engine.dispose()


@pytest.fixture
def clock(monkeypatch):
    state = {"day": D1}

    def now():
        return datetime.combine(state["day"], time(11, 0), tzinfo=zone())

    monkeypatch.setattr(postings_module, "now", now)
    monkeypatch.setattr(postings_module, "today", lambda: state["day"])
    return state


def _group(s, names=("Asha", "Bina", "Chanda")):
    group = Group(name="Asha SHG")
    s.add(group)
    s.flush()
    ids = []
    for name in names:
        m = Member(group_id=group.id, name_roman=name, name_devanagari="दीदी", joined_on=date(2024, 1, 10))
        s.add(m)
        s.flush()
        ids.append(m.id)
    set_bylaws(s, group.id, {"loan_interest_percent_per_month": 2, "loan_period_months": 12, "max_loan": 20_000},
               effective_from=D0, resolution="Founding rules", set_by="test")
    post(s, group.id, [debit(CASH, 100_000), credit(GRANTS, 100_000)], key="grant", kind="group", created_by="test")
    return group.id, ids


def _meeting(s, clock, group_id, day):
    clock["day"] = day
    number = len(s.exec(select(Meeting).where(Meeting.group_id == group_id)).all()) + 1
    m = Meeting(group_id=group_id, number=number, date=day, status="open")
    s.add(m)
    s.flush()
    return m


def _approve(s, p):
    p.status = APPROVED
    execute(s, p)
    assert p.status == EXECUTED, p.result
    return p


def _pay(s, group_id, member_id, meeting, amount):
    """A confirmed kisht, as meetings.turns posts it: split by what her schedules say is owed."""
    owed = owed_now(s, group_id, member_id, meeting.date, rate_percent=2, meetings_per_month=1)
    split = engine_split(amount, position_of(s, group_id, member_id).loan, 2, 1, owed)
    rows = [Entry(t, a, CONFIRMED) for t, a in ((INTEREST, split.interest), (PRINCIPAL, split.principal)) if a]
    post(s, group_id, turn_lines(member_id, rows), key=f"turn:{new_id()}", kind=TURN, created_by="test",
         meeting_id=meeting.id, member_id=member_id)
    refresh_status(s, group_id, member_id, meeting.date)
    return split


def _loan_through_proposals(s, clock, group_id, member_id, amount, months, **terms):
    """Request, "haan", appraisal, the group's yes, and the office bearers' approval: the only way in."""
    meeting = _meeting(s, clock, group_id, D1)
    row = request_loan(s, group_id, member_id, amount=amount, purpose="silai machine", period_months=months,
                       requested_by="test", today=D1)
    assert "सही है?" in read_back(s, row).speak
    confirm_request(s, row, said="haan")
    appraise(s, row.id, today=D1)
    record_group_decision(s, row.id, decision="approved", yes=3, no=0, meeting=meeting, today=D1)
    p = propose_disbursement(s, row.id, terms=terms, requested_by="test", meeting_id=meeting.id, today=D1)
    assert s.exec(select(Loan).where(Loan.member_id == member_id)).first() is None     # nothing before approval
    _approve(s, p)
    loan = s.exec(select(Loan).where(Loan.proposal_id == p.id)).one()
    assert row.status == "disbursed" and row.loan_id == loan.id
    return loan


def _account(s, group_id, code):
    return balance_of(s, accounts_by_code(s, group_id)[code])


# ---- Schedules --------------------------------------------------------------------------------

@given(principal=st.integers(1, 500_000), rate=st.integers(0, 10), months=st.integers(1, 36),
       quiet=st.integers(0, 6), method=st.sampled_from(["declining", "flat"]),
       frequency=st.sampled_from(["monthly", "fortnightly", "weekly"]))
def test_every_schedule_sums_to_principal_plus_interest_to_the_rupee(principal, rate, months, quiet, method,
                                                                    frequency):
    quiet = min(quiet, months - 1)
    rows = make_schedule(principal, member_rate(rate), months=months, starts_on=D1, method=method,
                         frequency=frequency, moratorium_months=quiet)
    k = {"monthly": 1, "fortnightly": 2, "weekly": 4}[frequency]
    assert len(rows) == months * k
    assert sum(r.principal for r in rows) == principal
    assert sum(r.total for r in rows) == principal + sum(r.interest for r in rows)
    assert all(r.principal == 0 for r in rows[:quiet * k])
    assert [r.due_on for r in rows] == sorted({r.due_on for r in rows})
    paying = [r.principal for r in rows[quiet * k:]]
    assert max(paying) - min(paying) <= 1
    if method == "flat":
        assert sum(r.interest for r in rows) == half_up(principal * rate * months, 100)


def test_declining_flat_moratorium_and_weekly_examples():
    declining = make_schedule(12_000, member_rate(2), months=6, starts_on=D1)
    assert [(r.due_on, r.principal, r.interest) for r in declining] == [
        (DUE[0], 2000, 240), (DUE[1], 2000, 200), (DUE[2], 2000, 160), (DUE[3], 2000, 120), (DUE[4], 2000, 80),
        (DUE[5], 2000, 40)]
    flat = make_schedule(12_000, member_rate(2), months=6, starts_on=D1, method="flat")
    assert {r.interest for r in flat} == {240} and sum(r.interest for r in flat) == 1440
    quiet = make_schedule(6000, member_rate(1), months=3, starts_on=D1, moratorium_months=1)
    assert [(r.principal, r.interest) for r in quiet] == [(0, 60), (3000, 60), (3000, 30)]
    weekly = make_schedule(5000, member_rate(1), months=1, starts_on=D1, frequency="weekly")
    assert weekly[0].interest == 13 and weekly[0].due_on == date(2026, 4, 12)      # 12.50 rounds half up
    vo = make_schedule(50_000, group_rate(1200), months=12, starts_on=D1)
    assert vo[0].interest == 500 and vo[0].principal == 4167 and sum(r.principal for r in vo) == 50_000
    assert make_schedule(1000, member_rate(1), months=1, starts_on=date(2026, 1, 31))[0].due_on == date(2026, 2, 28)
    assert [bucket(d) for d in (0, 1, 30, 31, 90, 91)] == ["on_time", "1_30", "1_30", "31_90", "31_90", "over_90"]


# ---- A loan from request to closure ----------------------------------------------------------

def test_request_to_closure_only_through_approved_proposals(engine, clock):
    with scoped_session(engine, SYSTEM) as s:
        group_id, (asha, _, _) = _group(s)
        loan = _loan_through_proposals(s, clock, group_id, asha, 12_000, 6)
        assert (loan.status, loan.disbursed_on, loan.amount) == ("active", D1, 12_000)
        assert _account(s, group_id, loan_code(asha)) == 12_000
        assert owed_now(s, group_id, asha, D1, rate_percent=2, meetings_per_month=1) == ()   # nothing due yet

        # May: the first instalment, on time.
        m = _meeting(s, clock, group_id, DUE[0])
        assert owed_now(s, group_id, asha, DUE[0], rate_percent=2, meetings_per_month=1) == (
            ("interest", 240), ("principal", 2000))
        split = _pay(s, group_id, asha, m, 2240)
        assert (split.interest, split.principal, split.shortfall) == (240, 2000, 0)

        # June: nothing paid. July: June's instalment is 30 days late; overdue is paid first.
        _meeting(s, clock, group_id, DUE[1])
        m = _meeting(s, clock, group_id, DUE[2])
        late = overdue_of(s, loan.id, DUE[2])
        assert (late.days_late, late.amount, late.bucket, late.instalments) == (30, 2200, "1_30", 1)
        assert member_overdue(s, group_id, asha, DUE[2]) == late
        assert split_repayment(s, loan.id, 2300, DUE[2]).interest == 300
        split = _pay(s, group_id, asha, m, 2300)
        assert (split.interest, split.principal, split.shortfall) == (300, 2000, 60)
        assert overdue_of(s, loan.id, DUE[2]).amount == 0

        # Rescheduled: 8,000 over four months; July's unpaid 60 interest is carried, the old schedule kept.
        p = propose_reschedule(s, loan.id, months=4, reason="fasal kharab", requested_by="test", meeting_id=m.id,
                               today=DUE[2])
        assert p.required_count == 2 and "किस्तें" in describe(s, p).speak
        _approve(s, p)
        versions = s.exec(select(LoanSchedule).where(LoanSchedule.loan_id == loan.id)
                          .order_by(LoanSchedule.version)).all()
        assert [(v.version, v.principal, v.carried_interest) for v in versions] == [(1, 12_000, 0), (2, 8000, 60)]
        mine = member_loans(s, group_id, asha)
        assert [(x.due_on, x.principal, x.interest) for x in mine.loans[0].slots] == [
            (DUE[3], 2000, 220), (DUE[4], 2000, 120), (DUE[5], 2000, 80), (DUE[6], 2000, 40)]

        m = _meeting(s, clock, group_id, DUE[3])
        assert _pay(s, group_id, asha, m, 2220).principal == 2000
        with pytest.raises(ApiError) as refused:
            close_loan(s, loan.id, DUE[3])
        assert refused.value.code == "loan_not_repaid"

        # September: she pays it all off. The interest of instalments not yet due is never owed.
        m = _meeting(s, clock, group_id, DUE[4])
        split = _pay(s, group_id, asha, m, 6120)
        assert (split.interest, split.principal, split.excess) == (120, 6000, 0)
        s.refresh(loan)
        assert (loan.status, loan.closed_on) == ("closed", DUE[4])
        assert _account(s, group_id, loan_code(asha)) == 0
        assert owed_now(s, group_id, asha, DUE[6], rate_percent=2, meetings_per_month=1) == ()
        assert trial_balance(s, group_id).balanced


def test_opening_balance_shares_her_payments_with_a_new_loan(engine, clock):
    with scoped_session(engine, SYSTEM) as s:
        group_id, (_, bina, _) = _group(s)
        clock["day"] = D0
        post(s, group_id, member_opening_lines(bina, 0, 3000), key="opening", kind=OPENING, created_by="test",
             member_id=bina)
        loan = _loan_through_proposals(s, clock, group_id, bina, 4000, 2, method="flat")
        m = _meeting(s, clock, group_id, DUE[0])
        assert owed_now(s, group_id, bina, DUE[0], rate_percent=2, meetings_per_month=1) == (
            ("interest", 80), ("interest", 60), ("principal", 2000))      # her instalment, interest on 3,000, principal
        split = _pay(s, group_id, bina, m, 3140)
        assert (split.interest, split.principal) == (140, 3000)
        mine = member_loans(s, group_id, bina)
        assert (mine.legacy, mine.loans[0].outstanding, mine.unplaced) == (2000, 2000, 0)
        assert mine.outstanding == _account(s, group_id, loan_code(bina)) == 4000
        assert position_of(s, group_id, bina, DUE[1], with_dues=True).interest_due == 80 + 40
        assert loan.status == "active"


def test_write_off_needs_all_three_and_a_resolution(engine, clock):
    with scoped_session(engine, SYSTEM) as s:
        group_id, (_, _, chanda) = _group(s)
        loan = _loan_through_proposals(s, clock, group_id, chanda, 3000, 3)
        m = _meeting(s, clock, group_id, DUE[2])
        assert overdue_of(s, loan.id, DUE[2]).bucket == "31_90"                # May's instalment, 61 days late
        with pytest.raises(ApiError) as refused:
            propose_write_off(s, loan.id, resolution="  ", requested_by="test", meeting_id=m.id, today=DUE[2])
        assert refused.value.code == "resolution_required"
        p = propose_write_off(s, loan.id, resolution="Didi ka dehaant ho gaya", requested_by="test", meeting_id=m.id,
                              today=DUE[2])
        assert p.required_count == 3 and "माफ़" in describe(s, p).speak
        _approve(s, p)
        s.refresh(loan)
        assert loan.status == "written_off" and loan.write_off_entry_id
        assert _account(s, group_id, loan_code(chanda)) == 0 and _account(s, group_id, WRITE_OFF) == 3000
        assert member_loans(s, group_id, chanda).outstanding == 0
        assert trial_balance(s, group_id).balanced
        with pytest.raises(ApiError):
            propose_write_off(s, loan.id, resolution="again", requested_by="test", meeting_id=m.id, today=DUE[2])


def test_requests_lapse_need_appraisal_and_a_tally_that_matches(engine, clock):
    with scoped_session(engine, SYSTEM) as s:
        group_id, (asha, bina, chanda) = _group(s)
        meeting = _meeting(s, clock, group_id, D1)

        def ask(member, **kw):
            row = request_loan(s, group_id, member, amount=kw.pop("amount", 5000), purpose="bakri",
                               period_months=kw.pop("months", 6), requested_by="test", today=D1, **kw)
            confirm_request(s, row, said="haan")
            return row

        for kw, code in (({"months": 13}, "loan_period_too_long"), ({"category": "party"}, "unknown_category"),
                         ({"valid_until": date(2026, 4, 1)}, "loan_validity_past")):
            with pytest.raises(ApiError) as refused:
                ask(asha, **kw)
            assert refused.value.code == code

        row = ask(asha)
        with pytest.raises(ApiError) as refused:
            record_group_decision(s, row.id, decision="approved", yes=3, no=0, meeting=meeting, today=D1)
        assert refused.value.code == "needs_appraisal"
        with pytest.raises(ApiError) as refused:
            propose_disbursement(s, row.id, requested_by="test", meeting_id=meeting.id, today=D1)
        assert refused.value.code == "loan_not_approved"
        checks = {c["key"]: c for c in appraise(s, row.id, today=D1).as_dict()["checks"]}
        assert checks["bylaw_limit"]["limit"] == 20_000 and checks["bylaw_limit"]["ok"] is True
        assert checks["fund"]["ok"] is True and checks["overdue"]["ok"] is True
        assert checks["repayment_capacity"]["ok"] is None and checks["months_in_group"]["value"] == 26
        with pytest.raises(ApiError) as refused:
            record_group_decision(s, row.id, decision="approved", yes=2, no=3, meeting=meeting, today=D1)
        assert refused.value.code == "loan_tally"
        _, line = record_group_decision(s, row.id, decision="declined", yes=1, no=4, meeting=meeting, today=D1)
        assert "नामंज़ूर" in line.speak and row.status == "declined"

        too_big = ask(bina, amount=25_000)
        assert appraise(s, too_big.id, today=D1).problems == ["bylaw_limit"]
        late = ask(chanda, valid_until=date(2026, 4, 10))
        appraise(s, late.id, today=D1)
        with pytest.raises(ApiError) as refused:
            record_group_decision(s, late.id, decision="approved", yes=3, no=0, meeting=meeting,
                                  today=date(2026, 4, 11))
        assert refused.value.code == "loan_request_lapsed" and late.status == "lapsed"

        nahi = request_loan(s, group_id, asha, amount=1000, purpose="dawai", period_months=2, requested_by="test",
                            today=D1)
        confirm_request(s, nahi, said="nahi")
        assert nahi.status == "cancelled"
        plan = credit_plan(s, group_id, today=D1)
        assert [r["amount"] for r in plan["rows"]] == [25_000] and plan["by_category"] == {"income": 25_000}


# ---- The group's own loans --------------------------------------------------------------------

def test_group_borrowing_dues_repayment_cash_credit_and_subvention(engine, clock):
    with scoped_session(engine, SYSTEM) as s:
        group_id, _ = _group(s)
        meeting = _meeting(s, clock, group_id, D1)
        vo = record_group_borrowing(s, meeting, institution="VO", loan_type="cif", amount=50_000,
                                    rate_bp_per_year=1200, period_months=12, disbursed_on=D1, mode="cash",
                                    account_number="SB-0012-3456", lender_name="Pragati VO", created_by="test")
        assert vo.account_last4 == "3456" and "सही है?" in group_line(vo).speak
        assert _account(s, group_id, BORROWING["VO"]) == 0                     # nothing before "haan"
        confirm_group_borrowing(s, vo, said="haan", confirmed_by="test")
        assert vo.status == "active" and _account(s, group_id, BORROWING["VO"]) == 50_000

        dues = group_dues(s, group_id, DUE[0])
        assert dues["by_lender"] == {"VO": 4667} and dues["loans"][0]["interest_due"] == 500
        assert [p["product"] for p in list_products(s, group_id, D1)] == ["internal", "vo_cif"]

        m = _meeting(s, clock, group_id, DUE[0])
        p = repay_group_loan(s, vo.id, amount=4667, requested_by="test", meeting_id=m.id, today=DUE[0])
        assert p.required_count == 2 and "ब्याज" in describe(s, p).speak
        _approve(s, p)
        paid = s.exec(select(GroupLoanPayment).where(GroupLoanPayment.group_loan_id == vo.id)).one()
        assert (paid.interest, paid.principal) == (500, 4167)
        assert group_dues(s, group_id, DUE[0])["total"] == 0
        assert _account(s, group_id, BORROWING["VO"]) == 45_833 and _account(s, group_id, INTEREST_PAID) == 500
        late = group_dues(s, group_id, DUE[2])["loans"][0]
        assert (late["days_late"], late["bucket"]) == (30, "1_30")                 # June's instalment
        with pytest.raises(ApiError) as refused:
            repay_group_loan(s, vo.id, amount=60_000, requested_by="test", meeting_id=m.id, today=DUE[0])
        assert refused.value.code == "group_loan_too_much"

        cc = record_group_borrowing(s, m, institution="Bank", loan_type="cash_credit", amount=30_000,
                                    rate_bp_per_year=1100, period_months=12, disbursed_on=DUE[0], credit_limit=100_000,
                                    drawing_power=80_000, renewal_on=date(2026, 5, 25), created_by="test")
        confirm_group_borrowing(s, cc, said="haan", confirmed_by="test")
        status = cash_credit_status(s, cc.id, DUE[0])
        assert (status["used"], status["available"], status["renewal_due"]) == (30_000, 50_000, True)
        p = repay_group_loan(s, cc.id, amount=1100, interest=1100, mode="bank", requested_by="test",
                             meeting_id=m.id, today=DUE[0])
        _approve(s, p)
        estimate = subvention_estimate(s, group_id, D1, DUE[0])
        assert estimate["label"] == "estimate" and estimate["total"] == 400       # 1,100 x (11% - 7%) / 11%
        assert trial_balance(s, group_id).balanced

        with pytest.raises(ApiError) as refused:
            record_group_borrowing(s, m, institution="Bank", loan_type="cash_credit", amount=90_000,
                                   rate_bp_per_year=1100, period_months=12, disbursed_on=DUE[0],
                                   credit_limit=100_000, drawing_power=80_000, created_by="test")
        assert refused.value.code == "cash_credit_limit"
