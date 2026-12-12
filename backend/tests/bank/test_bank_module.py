"""The bank module's table (state 9): bank transactions read back (withdrawals and transfers only
through approved proposals), the passbook parser, statement files stored once, reconciliation in
which matched rows equal the statement and unmatched rows become tasks, the balance check, and UPI
requests whose credit counts only after her "haan". Entries are dated by when they were posted, so
the tests set the clock.
"""

from __future__ import annotations

import base64
import secrets
from datetime import date, datetime, time
from urllib.parse import parse_qs, urlparse

import pytest
from sqlmodel import select

import app.ledger.postings as postings_module
from app.approvals.models import APPROVED, EXECUTED
from app.approvals.proposals import describe, execute
from app.bank.models import BankStatementLine, BankTask
from app.bank.passbook_scan import parse_passbook_text, scan_passbook, confirm_row, row_line, to_rupees
from app.bank.reconcile import check_balance, finish_task, reconcile, tasks_of
from app.bank.statements import import_statement, lines_of
from app.bank.transactions import book_balance, confirm_bank_transaction, read_back, record_bank_transaction
from app.bank.upi import confirm_upi_credit, match_upi_credit, read_back as upi_read_back, upi_request
from app.core.database import SYSTEM, make_engine, scoped_session
from app.core.errors import ApiError
from app.core.settings import Settings
from app.core.time import zone
from app.ledger.accounts import (BANK, BANK_CHARGES, BANK_INTEREST, CASH, GRANTS, INTEREST, accounts_by_code,
                                 bank_code, loan_code, savings_code)
from app.ledger.positions import balance_of, position_of, trial_balance
from app.ledger.postings import credit, debit, post
from app.models import Group, Meeting, Member
from app.registry.bank_accounts import add_bank_account, set_upi_address
from app.registry.bylaws import set_bylaws

KEY = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode()
SETTINGS = Settings(field_encryption_key=KEY)
D0 = date(2026, 3, 20)
D1 = date(2026, 4, 5)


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


def _group(s):
    group = Group(name="Asha SHG")
    s.add(group)
    s.flush()
    ids = []
    for name in ("Asha", "Bina"):
        m = Member(group_id=group.id, name_roman=name, name_devanagari="दीदी", joined_on=date(2024, 1, 10))
        s.add(m)
        s.flush()
        ids.append(m.id)
    set_bylaws(s, group.id, {"loan_interest_percent_per_month": 2}, effective_from=D0, resolution="Founding rules",
               set_by="test")
    post(s, group.id, [debit(CASH, 50_000), credit(GRANTS, 50_000)], key="grant", kind="group", created_by="test")
    main = add_bank_account(s, SETTINGS, group.id, bank_name="SBI", branch="Rampur", ifsc="SBIN0001234",
                            number="123456789012", added_by="test")
    other = add_bank_account(s, SETTINGS, group.id, bank_name="Gramin Bank", branch="Rampur", ifsc="BKID0RRB123",
                             number="998877665544", added_by="test")
    return group.id, ids, main, other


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


def _bal(s, group_id, code):
    return balance_of(s, accounts_by_code(s, group_id)[code])


def _record(s, group_id, account, kind, amount, day, meeting=None, **more):
    return record_bank_transaction(s, group_id, account.id, kind, amount=amount, value_date=day, today=day,
                                   created_by="test", meeting=meeting, **more)


# ---- record_bank_transaction ---------------------------------------------------------------------

def test_money_in_posts_on_haan_and_money_out_only_through_proposals(engine, clock):
    with scoped_session(engine, SYSTEM) as s:
        group_id, _, main, other = _group(s)
        meeting = _meeting(s, clock, group_id, D1)

        deposit = _record(s, group_id, main, "deposit", 20_000, D1)
        line = read_back(s, deposit)
        assert "20,000" in line.show and "XXXX9012" in line.show and line.speak.endswith("सही है?")
        assert _bal(s, group_id, BANK) == 0                        # nothing before "haan"
        with pytest.raises(ApiError):
            confirm_bank_transaction(s, deposit, said="pata nahi", confirmed_by="test")
        confirm_bank_transaction(s, deposit, said="haan", confirmed_by="test")
        assert deposit.status == "posted"
        assert (_bal(s, group_id, BANK), _bal(s, group_id, CASH)) == (20_000, 30_000)   # primary: books' "bank"

        interest = _record(s, group_id, main, "interest", 45, D1)
        charge = _record(s, group_id, main, "charge", 15, D1)
        confirm_bank_transaction(s, interest, said="haan ji", confirmed_by="test")
        confirm_bank_transaction(s, charge, said="sahi hai", confirmed_by="test")
        assert (_bal(s, group_id, BANK_INTEREST), _bal(s, group_id, BANK_CHARGES)) == (45, 15)
        assert book_balance(s, main) == 20_030

        cancelled = _record(s, group_id, main, "deposit", 500, D1)
        confirm_bank_transaction(s, cancelled, said="nahi", confirmed_by="test")
        assert cancelled.status == "cancelled" and book_balance(s, main) == 20_030

        with pytest.raises(ApiError) as no_meeting:
            _record(s, group_id, main, "withdrawal", 1000, D1)
        assert no_meeting.value.code == "needs_meeting"
        with pytest.raises(ApiError) as too_much:
            _record(s, group_id, main, "withdrawal", 50_000, D1, meeting=meeting)
        assert too_much.value.code == "not_enough"
        with pytest.raises(ApiError):
            _record(s, group_id, main, "transfer", 100, D1, meeting=meeting)          # to which account?

        withdrawal = _record(s, group_id, main, "withdrawal", 3000, D1, meeting=meeting, mode="cheque",
                             cheque_no="000123")
        transfer = _record(s, group_id, main, "transfer", 2000, D1, meeting=meeting, to_account_id=other.id)
        confirm_bank_transaction(s, withdrawal, said="haan", confirmed_by="test")
        confirm_bank_transaction(s, transfer, said="haan", confirmed_by="test")
        assert (withdrawal.status, transfer.status) == ("proposed", "proposed")
        assert book_balance(s, main) == 20_030                    # proposals move nothing
        from app.approvals.models import Proposal
        p_out, p_move = s.get(Proposal, withdrawal.proposal_id), s.get(Proposal, transfer.proposal_id)
        assert (p_out.kind, p_out.required_count, p_move.kind) == ("bank_withdrawal", 2, "bank_transfer")
        assert "XXXX5544" in describe(s, p_move).show
        _approve(s, p_out)
        _approve(s, p_move)
        assert (book_balance(s, main), book_balance(s, other)) == (15_030, 2000)
        assert _bal(s, group_id, bank_code(other.id)) == 2000 and _bal(s, group_id, CASH) == 33_000
        assert trial_balance(s, group_id).balanced


# ---- scan_passbook -------------------------------------------------------------------------------

PASSBOOK = """STATE BANK  PASSBOOK
BALANCE B/F 7,500.00
01/04/2026 BY CASH 5,000.00 12,500.00
05/04/2026 TO CHQ NO 000123 2,000.00 10,500.00
30-06-26 INT. CREDIT 45.50 10,545.50
02 Jul 2026 SMS CHGS 15.00 Dr 10,530.50
०३/०७/२०२६ जमा 1,000.00
04/07/2026 NEFT 250.00
"""


def test_the_passbook_parser_reads_dates_amounts_and_which_way_the_money_went():
    rows = parse_passbook_text(PASSBOOK)
    got = [(r.value_date, r.direction, r.amount, r.balance, r.paise_rounded) for r in rows]
    assert got == [
        (date(2026, 4, 1), "in", 5000, 12_500, False),          # the balance went up by the amount
        (date(2026, 4, 5), "out", 2000, 10_500, False),
        (date(2026, 6, 30), "in", 46, 10_546, True),            # paise rounded half up, and flagged
        (date(2026, 7, 2), "out", 15, 10_531, True),            # "Dr" after the amount
        (date(2026, 7, 3), "in", 1000, None, False),            # Devanagari digits; जमा says in
        (date(2026, 7, 4), "", 250, None, False),               # nothing says which way: she is asked
    ]
    assert rows[1].cheque_no == "000123" and rows[2].narration == "INT. CREDIT"
    assert to_rupees(4549) == (45, True) and to_rupees(4550) == (46, True) and to_rupees(-150) == (-2, True)


def test_scanned_rows_are_candidates_until_she_says_haan(engine):
    with scoped_session(engine, SYSTEM) as s:
        group_id, _, main, _ = _group(s)
        with pytest.raises(ApiError) as off:
            scan_passbook(s, SETTINGS, main, created_by="test", image=b"\xff\xd8photo", content_type="image/jpeg")
        assert off.value.code == "ocr_not_running"
        added, known = scan_passbook(s, SETTINGS, main, created_by="test", text=PASSBOOK)
        assert (len(added), known) == (6, 0) and {r.status for r in added} == {"candidate"}
        assert scan_passbook(s, SETTINGS, main, created_by="test", text=PASSBOOK)[1] == 6   # the same page again
        first, last = added[0], added[-1]
        assert "आए" in row_line(first).speak and "आया या गया" in row_line(last).speak
        confirm_row(s, first, said="haan")
        with pytest.raises(ApiError) as which:
            confirm_row(s, last, said="haan")
        assert which.value.code == "direction_needed"
        confirm_row(s, last, said="haan", direction="in")
        confirm_row(s, added[1], said="nahi")
        assert [r.status for r in (first, added[1], last)] == ["open", "discarded", "open"]


# ---- import_statement ----------------------------------------------------------------------------

STATEMENT = b"""Account Statement,SBI Rampur
Account No,XXXX9012
,
Txn Date,Value Date,Description,Ref No./Cheque No.,Debit,Credit,Balance
01/04/2026,01/04/2026,BY CASH DEPOSIT,,,"20,000.00","20,000.00"
06/04/2026,06/04/2026,CHQ PAID 000123,000123,"3,000.00",,"17,000.00"
30/04/2026,30/04/2026,SMS CHARGES,,17.70,,"16,982.30"
30/04/2026,30/04/2026,INTEREST CREDIT,,,45.00,"17,027.30"
,,Closing balance,,,,
"""


def test_a_statement_file_is_stored_once_with_paise_rounded(engine):
    with scoped_session(engine, SYSTEM) as s:
        group_id, _, main, _ = _group(s)
        added, known = import_statement(s, main, STATEMENT, created_by="test", today=D1.replace(month=5))
        assert (len(added), known) == (4, 0)
        assert [(r.direction, r.amount, r.balance, r.paise_rounded) for r in added] == [
            ("in", 20_000, 20_000, False), ("out", 3000, 17_000, False), ("out", 18, 16_982, True),
            ("in", 45, 17_027, True)]
        assert added[1].reference == "000123" and {r.status for r in added} == {"open"}
        again = import_statement(s, main, STATEMENT, created_by="test", today=D1.replace(month=5))
        assert again == ([], 4)
        with pytest.raises(ApiError) as bad:
            import_statement(s, main, b"just,some,words\n1,2,3\n", created_by="test", today=D1)
        assert bad.value.code == "file_unreadable"
        dr_cr = b"Date,Narration,Amount,Dr/Cr,Balance\n2026-04-07,UPI XYZ,500.00,CR,17527.30\n"
        assert [(r.direction, r.amount) for r in import_statement(s, main, dr_cr, created_by="test",
                                                                    today=D1.replace(month=5))[0]] == [("in", 500)]


# ---- reconcile and check_balance -----------------------------------------------------------------

def test_matched_rows_equal_the_statement_and_unmatched_rows_become_tasks(engine, clock):
    with scoped_session(engine, SYSTEM) as s:
        group_id, _, main, _ = _group(s)
        meeting = _meeting(s, clock, group_id, D1)
        confirm_bank_transaction(s, _record(s, group_id, main, "deposit", 20_000, date(2026, 4, 1)),
                                 said="haan", confirmed_by="test")
        cheque = _record(s, group_id, main, "withdrawal", 3000, D1, meeting=meeting, cheque_no="000123")
        confirm_bank_transaction(s, cheque, said="haan", confirmed_by="test")
        from app.approvals.models import Proposal
        _approve(s, s.get(Proposal, cheque.proposal_id))
        late = _record(s, group_id, main, "withdrawal", 1000, D1, meeting=meeting, cheque_no="000124")
        confirm_bank_transaction(s, late, said="haan", confirmed_by="test")
        _approve(s, s.get(Proposal, late.proposal_id))           # a cheque the bank has not paid yet

        clock["day"] = date(2026, 5, 2)
        import_statement(s, main, STATEMENT, created_by="test", today=clock["day"])
        april = (date(2026, 4, 1), date(2026, 4, 30))
        result = reconcile(s, main, *april, by="test")

        statement = [r for r in lines_of(s, main) if april[0] <= r.value_date <= april[1]]
        assert len(result.matched) + len([i for i in result.unmatched_bank if i.value_date <= april[1]]) \
            == len(statement) == result.statement_rows == 4
        assert sum(i.amount for i in result.matched) == 23_000            # the deposit and cheque 000123
        cleared = next(i for i in result.matched if i.cheque_no == "000123")
        assert (cleared.cheque_type, cleared.cheque_status) == ("issued", "cleared")
        assert sorted((i.direction, i.amount) for i in result.unmatched_bank) == [("in", 45), ("out", 18)]
        tasks = tasks_of(s, group_id)
        assert len(tasks) == 2 == result.tasks_opened and {t.kind for t in tasks} == {"unmatched_line"}
        assert {t.statement_line_id for t in tasks} == {i.line_id for i in result.unmatched_bank}
        outstanding = result.unmatched_books[0]
        assert (outstanding.cheque_no, outstanding.cheque_status, result.issued_not_presented) == \
            ("000124", "not cleared", 1000)
        assert (result.book_balance, result.bank_balance) == (16_000, 17_027)
        assert result.adjusted_balance == 16_000 + 1000 + 45 - 18 and result.difference == 0

        again = reconcile(s, main, *april, by="test")                   # nothing new: no new tasks
        assert again.tasks_opened == 0 and len(tasks_of(s, group_id)) == 2

        # The treasurer records the charge and the interest; the next reconcile closes both tasks.
        for kind, amount in (("charge", 18), ("interest", 45)):
            confirm_bank_transaction(s, _record(s, group_id, main, kind, amount, date(2026, 4, 30)), said="haan",
                                     confirmed_by="test")
        done = reconcile(s, main, *april, by="test")
        assert len(done.matched) == 4 and done.unmatched_bank == [] and tasks_of(s, group_id) == []
        assert {t.note for t in tasks_of(s, group_id, "done")} == {"matched"}


def test_a_balance_that_differs_is_a_task_for_the_treasurer(engine, clock):
    with scoped_session(engine, SYSTEM) as s:
        group_id, _, main, _ = _group(s)
        confirm_bank_transaction(s, _record(s, group_id, main, "deposit", 5000, D1), said="haan", confirmed_by="test")
        off = check_balance(s, main, 5045, on=D1)
        assert (off.books, off.difference) == (5000, 45) and off.task_id
        again = check_balance(s, main, 5060, on=D1)
        assert again.task_id == off.task_id and s.get(BankTask, off.task_id).difference == 60   # one task, updated
        assert check_balance(s, main, 5000, on=D1).difference == 0
        assert tasks_of(s, group_id) == []
        other = check_balance(s, main, 4000, on=D1)
        task = s.get(BankTask, other.task_id)
        with pytest.raises(ApiError):
            finish_task(s, task, done_by="test", note="  ")
        finish_task(s, task, done_by="test", note="passbook not updated")
        assert task.status == "done"


# ---- UPI -----------------------------------------------------------------------------------------

def test_a_upi_payment_counts_only_after_she_hears_it(engine, clock):
    with scoped_session(engine, SYSTEM) as s:
        group_id, (asha, bina), main, _ = _group(s)
        with pytest.raises(ApiError) as none:
            upi_request(s, group_id, asha, 500, purpose="savings", created_by="test")
        assert none.value.code == "upi_not_given"
        with pytest.raises(ApiError):
            set_upi_address(s, main, "not an address")
        set_upi_address(s, main, "ashashg@sbi")

        row, link = upi_request(s, group_id, asha, 500, purpose="savings", created_by="test")
        query = parse_qs(urlparse(link).query)
        assert link.startswith("upi://pay?") and query["pa"] == ["ashashg@sbi"] and query["am"] == ["500.00"]
        assert query["tr"] == [row.id] and query["cu"] == ["INR"] and query["pn"] == ["Asha SHG"]
        with pytest.raises(ApiError) as no_loan:
            upi_request(s, group_id, bina, 300, purpose="repayment", created_by="test")
        assert no_loan.value.code == "no_loan"

        csv = (b"Date,Narration,Ref No,Debit,Credit,Balance\n"
               b"2026-04-05,UPI/ASHA/" + row.id.encode() + b",UTR123456789012,,500.00,500.00\n")
        import_statement(s, main, csv, created_by="test", today=D1)
        with pytest.raises(ApiError):
            match_upi_credit(s, group_id, "UTR000000000000")
        matched, line = match_upi_credit(s, group_id, "utr 123456789012")
        assert (matched.id, matched.status, line.status) == (row.id, "heard", "held")
        heard = upi_read_back(s, matched, D1)
        assert "500" in heard.show and "बचत" in heard.speak
        assert _bal(s, group_id, BANK) == 0                                # nothing before "haan"

        confirm_upi_credit(s, matched, said="nahi", confirmed_by="test", day=D1)
        assert (matched.status, line.status) == ("open", "open")
        matched, _ = match_upi_credit(s, group_id, "UTR123456789012")
        confirm_upi_credit(s, matched, said="haan", confirmed_by="test", day=D1)
        assert (matched.status, line.status, line.entry_id) == ("paid", "matched", matched.entry_id)
        assert _bal(s, group_id, BANK) == 500 and _bal(s, group_id, savings_code(asha)) == 500

        # A repayment pays her loan's interest first, then principal.
        post(s, group_id, [debit(loan_code(bina), 10_000), credit(CASH, 10_000)], key="old-loan", kind="opening",
             created_by="test", member_id=bina)
        pay, _ = upi_request(s, group_id, bina, 1200, purpose="repayment", created_by="test")
        twin, _ = upi_request(s, group_id, asha, 1200, purpose="savings", created_by="test")
        csv = b"Date,Narration,Ref No,Debit,Credit,Balance\n2026-04-05,UPI CREDIT,UTR999999999999,,1200.00,1700.00\n"
        import_statement(s, main, csv, created_by="test", today=D1)
        with pytest.raises(ApiError) as which:
            match_upi_credit(s, group_id, "UTR999999999999")
        assert which.value.code == "upi_ambiguous"                          # two requests of the same amount
        twin.status = "cancelled"
        matched, _ = match_upi_credit(s, group_id, "UTR999999999999")
        assert matched.id == pay.id and "ब्याज" in upi_read_back(s, matched, D1).speak
        confirm_upi_credit(s, matched, said="haan", confirmed_by="test", day=D1)
        assert _bal(s, group_id, INTEREST) == 200 and position_of(s, group_id, bina).loan == 9000
        assert trial_balance(s, group_id).balanced
        assert s.exec(select(BankStatementLine).where(BankStatementLine.status == "held")).all() == []


def test_cheque_numbers_and_cr_dr_marks_read_as_before():
    from app.bank.passbook_scan import _CHEQUE, parse_paise

    for text in ("Chq No. : 123456", "cheque:123456", "चेक 123456", "CHQ.NO.123456", "chq no 123456"):
        found = _CHEQUE.search(text)
        assert found and found.group(1) == "123456", text
    assert _CHEQUE.search("cheque 12345") is None
    assert parse_paise("1,234.50 Cr") == 123450
    assert parse_paise("1,234.50Dr.") == 123450
    assert parse_paise("1,234.50") == 123450


def test_a_long_run_of_spaces_does_not_hang_the_cheque_reader():
    import time

    from app.bank.passbook_scan import _CHEQUE

    started = time.monotonic()
    assert _CHEQUE.search("chq" + " " * 3000 + "x") is None
    assert time.monotonic() - started < 1
