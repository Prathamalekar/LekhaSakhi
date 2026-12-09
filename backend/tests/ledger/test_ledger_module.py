"""The ledger module's table (state 6): the chart, dated balances, the four books, the statements
and how they tie, closed periods, the daily fingerprint, the share-out, the settlement and the
rebuild. Entries are dated by when they were posted, so the tests set the clock per entry.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

import pytest
from hypothesis import given, strategies as st

import app.ledger.postings as postings_module
from app.approvals.models import APPROVED
from app.approvals.proposals import execute
from app.core.database import SYSTEM, make_engine, scoped_session
from app.core.errors import ApiError
from app.core.time import zone
from app.ledger.accounts import (BANK, BANK_LOAN, BORROWING, CASH, EXPENSES, FINE, GRANTS, INTEREST, INTEREST_PAID,
                                 INVESTMENT, REVOLVING_FUND, SURPLUS, VOLUNTARY, accounts_by_code, dividend_code,
                                 loan_code, open_accounts, savings_code)
from app.ledger.books import bank_book, cash_book, general_ledger, loan_ledger
from app.ledger.fingerprint import daily_fingerprint, fingerprint_proof, merkle_root, verify_proof
from app.ledger.models import JournalEntry, Seal
from app.ledger.periods import close_period
from app.ledger.positions import account_balances, balance_of, position_of, trial_balance
from app.ledger.postings import credit, debit, member_opening_lines, post, reverse
from app.ledger.rebuild import rebuild_positions
from app.ledger.settlement import settle_member
from app.ledger.share_out import propose_share_out, split
from app.ledger.statements import balance_sheet, income_and_expenditure, receipts_and_payments
from app.models import Group, Meeting, Member
from app.registry.models import BankAccount

D0 = date(2026, 3, 20)            # before the app: opening balances (financial year 2025-26)
D1, D2, D3 = date(2026, 4, 5), date(2026, 4, 20), date(2026, 5, 6)     # financial year 2026-27
TODAY = date(2027, 5, 10)


@pytest.fixture
def engine(fresh_db):
    engine = make_engine(fresh_db)
    yield engine
    engine.dispose()


@pytest.fixture
def clock(monkeypatch):
    """Set the day entries are posted on (11 am India time) and what "today" is."""
    state = {"day": D1, "today": TODAY}

    def now():
        return datetime.combine(state["day"], time(11, 0), tzinfo=zone())

    monkeypatch.setattr(postings_module, "now", now)
    monkeypatch.setattr(postings_module, "today", lambda: state["today"])
    return state


def _group(s, members=3):
    group = Group(name="Asha SHG")
    s.add(group)
    s.flush()
    ids = []
    for i in range(members):
        m = Member(group_id=group.id, name_roman=f"Didi {i}", name_devanagari="दीदी")
        s.add(m)
        s.flush()
        ids.append(m.id)
    return group.id, ids


def _meeting(s, group_id, day, number=1, status="open"):
    m = Meeting(group_id=group_id, number=number, date=day, status=status)
    s.add(m)
    s.flush()
    return m


def _year_of_books(s, clock, group_id, a, b):
    """Opening balances, a turn, a loan, cash to the bank, a grant, an expense and a VO loan."""
    clock["day"] = D0
    post(s, group_id, member_opening_lines(a, 1000, 0), key="open-a", kind="opening", created_by="t")
    post(s, group_id, member_opening_lines(b, 500, 300), key="open-b", kind="opening", created_by="t")
    clock["day"] = D1
    post(s, group_id, [debit(CASH, 360), credit(savings_code(b), 100), credit(INTEREST, 50),
                       credit(loan_code(b), 200), credit(FINE, 10)], key="turn-b", kind="turn", created_by="t",
         member_id=b)
    post(s, group_id, [debit(CASH, 100), credit(savings_code(a), 100)], key="turn-a", kind="turn", created_by="t",
         member_id=a)
    clock["day"] = D2
    post(s, group_id, [debit(loan_code(a), 600), credit(CASH, 600)], key="loan-a", kind="loan", created_by="t",
         member_id=a)
    post(s, group_id, [debit(BANK, 400), credit(CASH, 400)], key="deposit", kind="group_payment", created_by="t")
    clock["day"] = D3
    post(s, group_id, [debit(BANK, 2000), credit(GRANTS, 2000)], key="grant", kind="group_receipt", created_by="t")
    post(s, group_id, [debit(EXPENSES, 150), credit(BANK, 150)], key="expense", kind="group_payment", created_by="t")
    post(s, group_id, [debit(CASH, 5000), credit(BORROWING["VO"], 5000)], key="cif", kind="group_receipt",
         created_by="t")
    post(s, group_id, [debit(BORROWING["VO"], 1000), debit(INTEREST_PAID, 50), credit(CASH, 1050)], key="cif-pay",
         kind="group_payment", created_by="t")


# ---- open_accounts, balance_of, position_of ------------------------------------------------------

def test_the_chart_has_every_account_the_spec_names(engine, clock):
    with scoped_session(engine, SYSTEM) as s:
        group_id, (a, *_) = _group(s)
        s.add(BankAccount(group_id=group_id, bank_name="SBI", branch="Rampur", ifsc="SBIN0001234",
                          number_sealed="x", number_last4="4321", is_primary=True, added_by="t"))
        s.flush()
        accounts = open_accounts(s, group_id)
        for code in (CASH, BANK, INVESTMENT, INTEREST, FINE, GRANTS, REVOLVING_FUND, SURPLUS, EXPENSES, INTEREST_PAID,
                     BORROWING["VO"], BORROWING["CLF"], BANK_LOAN):
            assert code in accounts, code
        bank = [x for x in accounts.values() if x.head == "bank" and x.code != BANK]
        assert len(bank) == 1 and bank[0].name.endswith("XXXX4321")
        post(s, group_id, [debit(CASH, 100), credit(savings_code(a), 100)], key="k", kind="turn", created_by="t")
        mine = accounts_by_code(s, group_id)
        assert {savings_code(a), savings_code(a, VOLUNTARY), loan_code(a), dividend_code(a)} <= set(mine)
        assert mine[savings_code(a, VOLUNTARY)].savings_type == VOLUNTARY


def test_balances_and_positions_on_a_date(engine, clock):
    with scoped_session(engine, SYSTEM) as s:
        group_id, (a, b, _) = _group(s)
        _year_of_books(s, clock, group_id, a, b)
        cash = accounts_by_code(s, group_id)[CASH]
        assert balance_of(s, cash, D0) == 1000 + 200
        assert balance_of(s, cash, D1) == 1200 + 360 + 100
        assert balance_of(s, cash) == 1660 - 600 - 400 + 5000 - 1050
        assert position_of(s, group_id, b, D0).loan == 300
        assert position_of(s, group_id, b).loan == 100 and position_of(s, group_id, b).savings_total == 600
        assert position_of(s, group_id, a, D1).loan == 0 and position_of(s, group_id, a).loan == 600


def test_position_with_dues_counts_interest_and_unpaid_fines(engine, clock):
    from app.registry.bylaws import set_bylaws

    with scoped_session(engine, SYSTEM) as s:
        group_id, (a, *_) = _group(s)
        set_bylaws(s, group_id, {"loan_interest_percent_per_month": 2, "absence_fine": 20},
                   effective_from=D0, resolution="founding", set_by="t")
        clock["day"] = D1
        post(s, group_id, [debit(loan_code(a), 5000), credit(CASH, 5000)], key="l", kind="loan", created_by="t")
        held = _meeting(s, group_id, D1, status="closed")
        from app.meetings.models import Attendance
        s.add(Attendance(meeting_id=held.id, member_id=a, present=False))
        s.flush()
        pos = position_of(s, group_id, a, D2, with_dues=True)
        assert (pos.loan, pos.interest_due, pos.fines_due) == (5000, 100, 20)
        assert position_of(s, group_id, a, D2).interest_due == 0          # dues only when asked for


# ---- reverse after a seal ----------------------------------------------------------------------

def test_a_sealed_entry_is_reversed_only_with_an_approval(engine, clock):
    with scoped_session(engine, SYSTEM) as s:
        group_id, (a, *_) = _group(s)
        e = post(s, group_id, [debit(CASH, 100), credit(savings_code(a), 100)], key="k", kind="turn", created_by="t")
        unsealed = post(s, group_id, [debit(CASH, 50), credit(savings_code(a), 50)], key="k2", kind="turn",
                        created_by="t")
        m = _meeting(s, group_id, D1, status="sealed")
        s.add(Seal(group_id=group_id, meeting_id=m.id, seq=1, payload='{"last_entry_seq": 1}', payload_hash="ab" * 32,
                   prev_seal_hash="0" * 64, proposal_id="p"))
        s.flush()
        with pytest.raises(ApiError) as err:
            reverse(s, e.id, reason="wrong", created_by="t")
        assert err.value.code == "needs_approval"
        assert reverse(s, e.id, reason="wrong", created_by="t", proposal_id="approved-correction").reverses_id == e.id
        assert reverse(s, unsealed.id, reason="wrong", created_by="t").reverses_id == unsealed.id


# ---- the books and the statements ----------------------------------------------------------------

def test_the_books_run_to_the_same_balances_as_the_accounts(engine, clock):
    with scoped_session(engine, SYSTEM) as s:
        group_id, (a, b, _) = _group(s)
        _year_of_books(s, clock, group_id, a, b)
        start, end = D1, D3
        accounts = accounts_by_code(s, group_id)
        cb = cash_book(s, group_id, start, end)
        assert cb.opening == balance_of(s, accounts[CASH], D0) and cb.closing == balance_of(s, accounts[CASH], end)
        assert cb.opening + cb.total_in - cb.total_out == cb.closing
        assert [r.seq for r in cb.rows] == sorted(r.seq for r in cb.rows) and len(cb.rows) == 6
        bb = bank_book(s, group_id, start, end)
        assert (bb.opening, bb.total_in, bb.total_out, bb.closing) == (0, 2400, 150, 2250)
        ll = loan_ledger(s, group_id, start, end)
        her = {x.member_id: x for x in ll.members}
        assert (her[b].opening, her[b].rows[0].repaid, her[b].rows[0].interest, her[b].closing) == (300, 200, 50, 100)
        assert (her[a].rows[0].lent, her[a].closing) == (600, 600)
        vo = next(x for x in ll.borrowings if x.code == BORROWING["VO"])
        assert [(r.lent, r.repaid, r.interest) for r in vo.rows] == [(5000, 0, 0), (0, 1000, 50)] and vo.closing == 4000
        assert [x.member_id for x in loan_ledger(s, group_id, start, end, member_id=a).members] == [a]
        gl = general_ledger(s, group_id, start, end)
        on_end = {acc.code: amount for acc, amount in account_balances(s, group_id, end)}
        assert all(x.closing == on_end[x.code] for x in gl)
        assert sum(x.total_debit for x in gl) == sum(x.total_credit for x in gl)


def test_the_statements_tie_to_each_other(engine, clock):
    with scoped_session(engine, SYSTEM) as s:
        group_id, (a, b, _) = _group(s)
        _year_of_books(s, clock, group_id, a, b)
        assert trial_balance(s, group_id, D3).balanced and trial_balance(s, group_id, D0).balanced
        bs = balance_sheet(s, group_id, D3)
        assert bs.balanced
        rp = receipts_and_payments(s, group_id, D1, D3)
        assert rp.ties
        liquid = sum(x.amount for x in bs.assets if x.label in (CASH, "bank"))
        assert rp.closing == liquid
        assert rp.opening == sum(x.amount for x in balance_sheet(s, group_id, D0).assets if x.label in (CASH, "bank"))
        receipts = {x.label: x.amount for x in rp.receipts}
        payments = {x.label: x.amount for x in rp.payments}
        assert receipts[GRANTS] == 2000 and receipts["savings:compulsory"] == 200 and receipts["loan"] == 200
        assert payments["loan"] == 600 and payments[EXPENSES] == 150 and BANK not in receipts   # cash to bank: neither
        ie = income_and_expenditure(s, group_id, D1, D3)
        assert (ie.total_income, ie.total_expenditure, ie.surplus) == (60, 200, -140)
        current = next(x.amount for x in bs.equity if x.label == "current_surplus")
        assert current == income_and_expenditure(s, group_id, D0, D3).surplus
        whole = receipts_and_payments(s, group_id, D0, D3)
        assert whole.ties and {x.label for x in whole.receipts} >= {"brought_in"}


# ---- closed periods ------------------------------------------------------------------------------

def test_closing_a_month_locks_it(engine, clock):
    with scoped_session(engine, SYSTEM) as s:
        group_id, (a, b, _) = _group(s)
        _year_of_books(s, clock, group_id, a, b)
        april = date(2026, 4, 1)
        with pytest.raises(ApiError) as err:
            close_period(s, group_id, "month", april, closed_by="t", today=date(2026, 4, 30))
        assert err.value.code == "period_not_over"
        with pytest.raises(ApiError) as err:
            close_period(s, group_id, "month", date(2026, 4, 2), closed_by="t", today=TODAY)
        assert err.value.code == "bad_period"
        open_in_april = _meeting(s, group_id, date(2026, 4, 12), number=9, status="closed")
        with pytest.raises(ApiError) as err:
            close_period(s, group_id, "month", april, closed_by="t", today=TODAY)
        assert err.value.code == "period_unsealed"
        open_in_april.status = "sealed"
        s.add(open_in_april)
        period = close_period(s, group_id, "month", april, closed_by="t", today=TODAY)
        assert (period.end, period.closing_entry_id) == (date(2026, 4, 30), None) and len(period.statements_hash) == 64
        with pytest.raises(ApiError) as err:
            close_period(s, group_id, "month", april, closed_by="t", today=TODAY)
        assert err.value.code == "period_closed"
        clock["day"] = TODAY
        with pytest.raises(ApiError) as err:          # money for a meeting dated inside the closed month
            post(s, group_id, [debit(CASH, 10), credit(FINE, 10)], key="late", kind="turn", created_by="t",
                 meeting_id=open_in_april.id)
        assert err.value.code == "period_closed"
        post(s, group_id, [debit(CASH, 10), credit(FINE, 10)], key="now", kind="turn", created_by="t")
        clock["today"] = date(2026, 4, 30)            # a clock that says "inside the closed month"
        with pytest.raises(ApiError):
            post(s, group_id, [debit(CASH, 10), credit(FINE, 10)], key="back", kind="turn", created_by="t")


def test_closing_a_year_carries_its_surplus_forward(engine, clock):
    with scoped_session(engine, SYSTEM) as s:
        group_id, (a, b, _) = _group(s)
        _year_of_books(s, clock, group_id, a, b)
        clock["day"] = D3
        post(s, group_id, [debit(CASH, 1000), credit(INTEREST, 1000)], key="more", kind="turn", created_by="t")
        fy = date(2026, 4, 1)
        with pytest.raises(ApiError) as err:          # there were entries in 2025-26, which is not closed
            close_period(s, group_id, "year", fy, closed_by="t", today=TODAY)
        assert err.value.code == "close_previous_year"
        clock["day"] = TODAY
        first = close_period(s, group_id, "year", date(2025, 4, 1), closed_by="t", today=TODAY)
        assert first.closing_entry_id is None          # nothing earned before the app
        year = close_period(s, group_id, "year", fy, closed_by="t", today=TODAY)
        accounts = accounts_by_code(s, group_id)
        assert balance_of(s, accounts[SURPLUS]) == 1060 - 200
        assert balance_of(s, accounts[INTEREST]) == 0 and balance_of(s, accounts[INTEREST_PAID]) == 0
        closing = s.get(JournalEntry, year.closing_entry_id)
        assert closing.kind == "closing"
        assert income_and_expenditure(s, group_id, fy, date(2027, 3, 31)).surplus == 860   # closing entry left out
        bs = balance_sheet(s, group_id, TODAY)
        assert bs.balanced and not any(x.label == "current_surplus" for x in bs.equity)
        assert next(x.amount for x in bs.equity if x.label == SURPLUS) == 860


# ---- daily fingerprint -----------------------------------------------------------------------------

def test_the_daily_fingerprint_covers_every_groups_seals(engine, clock):
    day = date(2026, 4, 5)
    with scoped_session(engine, SYSTEM) as s:
        seals = []
        for n in range(3):
            group_id, _ = _group(s, members=1)
            m = _meeting(s, group_id, day, status="sealed")
            seal = Seal(group_id=group_id, meeting_id=m.id, seq=1, payload="{}", payload_hash=f"{n:02d}" * 32,
                        prev_seal_hash="0" * 64, proposal_id="p",
                        created_at=datetime.combine(day, time(10 + n), tzinfo=zone()))
            s.add(seal)
            seals.append(seal)
        s.flush()
        with pytest.raises(ApiError) as err:
            daily_fingerprint(s, day, today=day)
        assert err.value.code == "day_not_over"
        fp = daily_fingerprint(s, day, today=TODAY)
        assert (fp.seal_count, fp.matches) == (3, True)
        assert fp.root == merkle_root([x.payload_hash for x in seals])
        assert daily_fingerprint(s, day, today=TODAY) == fp                    # kept, and still matches
        assert daily_fingerprint(s, day - timedelta(days=1), today=TODAY).root == "0" * 64
        proof = fingerprint_proof(s, seals[1])
        assert verify_proof(proof.leaf, proof.path, fp.root)
        assert not verify_proof("ff" * 32, proof.path, fp.root)
        s.commit()


# ---- share-out ----------------------------------------------------------------------------------

@given(st.integers(min_value=0, max_value=10_00_000),
       st.dictionaries(st.text("abcdef", min_size=1, max_size=4), st.integers(min_value=1, max_value=1_00_000),
                       min_size=1, max_size=20))
def test_shares_are_whole_rupees_that_add_up_exactly(total, basis):
    shares = split(total, basis)
    assert sum(shares.values()) == (total if total else 0)
    assert all(isinstance(v, int) and v >= 0 for v in shares.values())
    weight = sum(basis.values())
    assert all(abs(shares[m] * weight - total * basis[m]) < weight for m in shares)


def test_the_share_out_declares_and_pays_each_share(engine, clock):
    with scoped_session(engine, SYSTEM) as s:
        group_id, (a, b, c) = _group(s)
        clock["day"] = D1
        post(s, group_id, member_opening_lines(a, 300, 0), key="o-a", kind="opening", created_by="t")
        post(s, group_id, member_opening_lines(b, 100, 0), key="o-b", kind="opening", created_by="t")
        post(s, group_id, [debit(CASH, 1001), credit(INTEREST, 1001)], key="i", kind="turn", created_by="t")
        clock["day"] = TODAY
        fy = date(2026, 4, 1)
        meeting = _meeting(s, group_id, TODAY)
        with pytest.raises(ApiError) as err:
            propose_share_out(s, group_id, fy, requested_by="t", meeting_id=meeting.id)
        assert err.value.code == "year_not_closed"
        close_period(s, group_id, "year", fy, closed_by="t", today=TODAY)
        p = propose_share_out(s, group_id, fy, requested_by="t", meeting_id=meeting.id)
        assert p.required_count == 3
        import json
        data = json.loads(p.payload)
        assert data["rule"] == "proportional" and data["total"] == 1001
        assert {m: amt for m, amt, _ in data["shares"]} == {a: 751, b: 250}       # 3:1, the odd rupee to a
        with pytest.raises(ApiError) as err:
            propose_share_out(s, group_id, fy, requested_by="t", meeting_id=meeting.id)
        assert err.value.code == "share_out_exists"
        p.status = APPROVED
        execute(s, p)
        assert p.status == "executed", p.result
        accounts = accounts_by_code(s, group_id)
        assert balance_of(s, accounts[SURPLUS]) == 0 and balance_of(s, accounts[dividend_code(a)]) == 0
        assert balance_of(s, accounts[CASH]) == 400 + 1001 - 1001
        assert rebuild_positions(s, group_id).matches


# ---- settlement ---------------------------------------------------------------------------------

def test_a_leaving_member_is_settled_once_approved(engine, clock):
    with scoped_session(engine, SYSTEM) as s:
        group_id, (a, b, _) = _group(s)
        clock["day"] = D1
        post(s, group_id, member_opening_lines(a, 2000, 500), key="o-a", kind="opening", created_by="t")
        post(s, group_id, member_opening_lines(b, 100, 900), key="o-b", kind="opening", created_by="t")
        post(s, group_id, [debit(CASH, 1000), credit(savings_code(b), 1000)], key="cash", kind="turn", created_by="t")
        meeting = _meeting(s, group_id, D2)
        with pytest.raises(ApiError) as err:
            settle_member(s, group_id, a, requested_by="t", meeting_id=meeting.id)
        assert err.value.code == "not_leaving"
        for m in (a, b):
            member = s.get(Member, m)
            member.settlement_pending = True
            s.add(member)
        s.flush()
        p = settle_member(s, group_id, a, requested_by="t", meeting_id=meeting.id)
        import json
        assert json.loads(p.payload) == {"savings": {"compulsory": 2000}, "dividend": 0, "loan": 500,
                                         "interest_due": 0, "fines_due": 0, "net": 1500}
        p.status = APPROVED
        execute(s, p)
        assert p.status == "executed", p.result
        settled = position_of(s, group_id, a)
        assert (settled.savings_total, settled.loan, settled.dividend) == (0, 0, 0)
        assert not s.get(Member, a).settlement_pending
        b_pos = position_of(s, group_id, b)
        assert b_pos.savings_total - b_pos.loan == 200
        clock["day"] = D2
        post(s, group_id, [debit(loan_code(b), 500), credit(CASH, 500)], key="more-loan", kind="loan", created_by="t")
        with pytest.raises(ApiError) as err:
            settle_member(s, group_id, b, requested_by="t", meeting_id=meeting.id)
        assert err.value.code == "settlement_owes" and "तीन सौ" in err.value.speak
        assert rebuild_positions(s, group_id).matches


def test_rebuild_replays_every_balance(engine, clock):
    with scoped_session(engine, SYSTEM) as s:
        group_id, (a, b, _) = _group(s)
        _year_of_books(s, clock, group_id, a, b)
        r = rebuild_positions(s, group_id)
        assert r.matches and r.entries == 10
        assert r.accounts[CASH] == balance_of(s, accounts_by_code(s, group_id)[CASH])
        assert r.positions[b].loan == 100 and r.positions[a].savings_total == 1100
