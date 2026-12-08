"""The double-entry books and the hash chain, against PostgreSQL.

Quality row: every entry balances, a reversal restores balances, balances computed from
postings match an independent model, and changing any single stored value makes the chain
check fail at that entry.
"""

from datetime import date

import pytest
from hypothesis import HealthCheck, given, settings, strategies as st
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlmodel import select

from app.core.database import SYSTEM, Scope, make_engine, scoped_session
from app.core.errors import ApiError
from app.ledger.accounts import CASH, EARNINGS, FINE, INTEREST, loan_code, savings_code
from app.ledger.chain import GENESIS, verify_chain
from app.ledger.engine import Entry
from app.ledger.models import Account, JournalEntry, Posting
from app.ledger.positions import group_totals, position_of, positions, trial_balance
from app.ledger.postings import Line, credit, debit, fund_action_lines, post, reverse, turn_lines
from app.models import Group, Member


@pytest.fixture
def engine(fresh_db):
    engine = make_engine(fresh_db)
    yield engine
    engine.dispose()


def _group(engine, name: str = "Asha SHG", members: int = 2) -> tuple[str, list[str]]:
    with scoped_session(engine, SYSTEM) as s:
        group = Group(name=name, savings_per_meeting=100, interest_rate_percent_per_month=1, meeting_frequency="monthly")
        s.add(group)
        s.flush()
        ids = []
        for i in range(members):
            m = Member(group_id=group.id, name_roman=f"Didi {i}", name_devanagari="दीदी")
            s.add(m)
            s.flush()
            ids.append(m.id)
        s.commit()
        return group.id, ids


def _post(engine, group_id, lines, key="k1", kind="test"):
    with scoped_session(engine, SYSTEM) as s:
        entry = post(s, group_id, lines, key=key, kind=kind, created_by="test")
        s.commit()
        return entry.id


def _deposit(member_id: str, amount: int) -> list[Line]:
    return fund_action_lines("deposit", member_id, amount)


# Posting rules
def test_an_entry_must_balance_and_use_whole_rupees(engine):
    group_id, (m,) = _group(engine, members=1)
    with scoped_session(engine, SYSTEM) as s:
        with pytest.raises(ValueError, match="debits must equal credits"):
            post(s, group_id, [debit(CASH, 100), credit(savings_code(m), 90)], key="x", kind="t", created_by="t")
        with pytest.raises(ValueError, match="at least two"):
            post(s, group_id, [debit(CASH, 100)], key="x", kind="t", created_by="t")
        with pytest.raises(ValueError, match="no open account"):
            post(s, group_id, [debit("cash:nowhere", 100), credit(CASH, 100)], key="x", kind="t", created_by="t")
    with pytest.raises(TypeError):
        debit(CASH, 100.5)
    with pytest.raises(ValueError):
        Line(CASH, debit=100, credit=100)
    with pytest.raises(ValueError):
        debit(CASH, -100)


def test_a_retried_entry_posts_once(engine):
    group_id, (m,) = _group(engine, members=1)
    first = _post(engine, group_id, _deposit(m, 100), key="turn:1")
    assert _post(engine, group_id, _deposit(m, 100), key="turn:1") == first
    with pytest.raises(ApiError) as caught:
        _post(engine, group_id, _deposit(m, 200), key="turn:1")
    assert caught.value.code == "already_posted"
    with scoped_session(engine, SYSTEM) as s:
        assert position_of(s, group_id, m).savings_total == 100


def test_each_entry_is_numbered_and_chained(engine):
    group_id, (a, b) = _group(engine)
    for n, member in enumerate((a, b, a), start=1):
        _post(engine, group_id, _deposit(member, 100 * n), key=f"k{n}")
    with scoped_session(engine, SYSTEM) as s:
        entries = s.exec(select(JournalEntry).where(JournalEntry.group_id == group_id).order_by(JournalEntry.seq)).all()
        assert [e.seq for e in entries] == [1, 2, 3]
        assert entries[0].prev_hash == GENESIS and entries[1].prev_hash == entries[0].hash
        check = verify_chain(s, group_id)
        assert (check.ok, check.entries, check.last_hash) == (True, 3, entries[2].hash)
        assert position_of(s, group_id, a).savings_total == 400


def test_two_groups_have_separate_chains_and_cannot_see_each_other(engine):
    asha, (a,) = _group(engine, "Asha", 1)
    pragati, (p,) = _group(engine, "Pragati", 1)
    _post(engine, asha, _deposit(a, 100))
    _post(engine, pragati, _deposit(p, 300))
    with scoped_session(engine, Scope(group_ids=(asha,))) as s:
        assert len(s.exec(select(JournalEntry)).all()) == 1
        assert {acc.group_id for acc in s.exec(select(Account)).all()} == {asha}
        assert sum(p.debit for p in s.exec(select(Posting)).all()) == 100
        assert verify_chain(s, asha).ok
        with pytest.raises((ValueError, DBAPIError)):
            post(s, pragati, _deposit(p, 50), key="sneak", kind="t", created_by="t")


def test_a_turn_credits_savings_loan_interest_and_fine(engine):
    group_id, (m,) = _group(engine, members=1)
    _post(engine, group_id, fund_action_lines("loan", m, 5000), key="loan")
    entries = [Entry("savings", 100, "confirmed"), Entry("interest", 50, "confirmed"),
               Entry("principal", 450, "confirmed"), Entry("fine", 10, "confirmed")]
    lines = turn_lines(m, entries)
    assert lines[0] == debit(CASH, 610)
    _post(engine, group_id, lines, key="turn")
    with scoped_session(engine, SYSTEM) as s:
        assert position_of(s, group_id, m).savings_total == 100 and position_of(s, group_id, m).loan == 4550
        totals = group_totals(s, group_id)
        assert (totals.earnings, totals.cash, totals.loans_out) == (60, -5000 + 610, 4550)
        codes = {c for c, *_ in trial_balance(s, group_id).rows}
        assert {CASH, INTEREST, FINE, EARNINGS, savings_code(m), loan_code(m)} <= codes
        assert trial_balance(s, group_id).balanced


# Reversals
def test_a_reversal_restores_every_balance_and_keeps_the_original(engine):
    group_id, (m,) = _group(engine, members=1)
    _post(engine, group_id, _deposit(m, 500), key="a")
    wrong = _post(engine, group_id, _deposit(m, 1000), key="b")
    with scoped_session(engine, SYSTEM) as s:
        before = group_totals(s, group_id)
        undo = reverse(s, wrong, reason="Galti se do baar", created_by="test")
        again = reverse(s, wrong, reason="Galti se do baar", created_by="test")
        s.commit()
        assert again.id == undo.id and undo.reverses_id == wrong
        after = group_totals(s, group_id)
        assert (after.savings, after.cash) == (before.savings - 1000, before.cash - 1000)
        assert position_of(s, group_id, m).savings_total == 500
        assert s.get(JournalEntry, wrong) is not None and verify_chain(s, group_id).ok
        with pytest.raises(ApiError):
            reverse(s, undo.id, reason="x", created_by="t")


# Nothing changes quietly
def test_the_books_are_append_only(engine):
    group_id, (m,) = _group(engine, members=1)
    _post(engine, group_id, _deposit(m, 100))
    with scoped_session(engine, SYSTEM) as s:            # as the app: not even allowed
        with pytest.raises(DBAPIError, match="permission denied"):
            s.execute(text("UPDATE posting SET credit = 1000 WHERE credit = 100"))
    with engine.begin() as conn, pytest.raises(DBAPIError, match="append-only"):   # as the owner: the trigger
        conn.execute(text("DELETE FROM journal_entry"))
    with engine.begin() as conn, pytest.raises(DBAPIError, match="never change"):
        conn.execute(text("UPDATE account SET member_id = NULL WHERE code LIKE 'savings:%'"))


def _tamper(engine, sql: str, table: str) -> None:
    """What someone with the database password could do: switch the trigger off and edit."""
    with engine.begin() as conn:
        conn.execute(text(f"ALTER TABLE {table} DISABLE TRIGGER USER"))
        conn.execute(text(sql))
        conn.execute(text(f"ALTER TABLE {table} ENABLE TRIGGER USER"))


@pytest.mark.parametrize("sql, table, problem", [
    ("UPDATE posting SET credit = 1000 WHERE credit = 200", "posting", "changed"),
    ("UPDATE posting SET debit = 1000 WHERE debit = 200", "posting", "changed"),
    ("UPDATE journal_entry SET narration = 'kuch aur' WHERE seq = 2", "journal_entry", "changed"),
    ("UPDATE journal_entry SET created_by = 'someone' WHERE seq = 2", "journal_entry", "changed"),
    ("DELETE FROM posting WHERE entry_id = (SELECT id FROM journal_entry WHERE seq = 2) AND line = 2", "posting", "changed"),
    ("UPDATE journal_entry SET seq = 9 WHERE seq = 2", "journal_entry", "missing"),
])
def test_changing_any_stored_value_breaks_the_chain_at_that_entry(engine, sql, table, problem):
    group_id, (a, b) = _group(engine)
    _post(engine, group_id, _deposit(a, 100), key="one")
    _post(engine, group_id, _deposit(b, 200), key="two")
    _post(engine, group_id, _deposit(a, 300), key="three")
    _tamper(engine, sql, table)
    with scoped_session(engine, SYSTEM) as s:
        check = verify_chain(s, group_id)
    assert (check.ok, check.broken_seq, check.problem) == (False, 2, problem)


def test_an_account_moved_to_another_member_breaks_the_chain(engine):
    group_id, (a, b) = _group(engine)
    _post(engine, group_id, _deposit(a, 100), key="one")
    _post(engine, group_id, _deposit(b, 200), key="two")
    _tamper(engine, f"UPDATE account SET code = 'savings:compulsory:{b}x' WHERE code = 'savings:compulsory:{b}'",
             "account")
    with scoped_session(engine, SYSTEM) as s:
        assert verify_chain(s, group_id).broken_seq == 2


# Property tests: random meetings, checked against a plain model of the money
ACTIONS = st.lists(st.tuples(st.sampled_from(["deposit", "loan", "withdrawal", "turn", "reverse"]),
                             st.integers(0, 2), st.integers(1, 5000)), min_size=1, max_size=25)


@settings(max_examples=25, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(actions=ACTIONS)
def test_any_sequence_of_entries_balances_and_matches_a_simple_model(engine, actions):
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE posting, journal_entry, account, member, \"group\" CASCADE"))
    group_id, members = _group(engine, members=3)
    model = {m: {"savings": 0, "loan": 0} for m in members}
    earnings = 0
    posted: list[tuple[str, dict]] = []
    with scoped_session(engine, SYSTEM) as s:
        for n, (kind, who, amount) in enumerate(actions):
            m = members[who]
            change = {"savings": 0, "loan": 0, "earnings": 0}
            if kind == "deposit":
                lines, change["savings"] = _deposit(m, amount), amount
            elif kind == "loan":
                lines, change["loan"] = fund_action_lines("loan", m, amount), amount
            elif kind == "withdrawal":
                lines, change["savings"] = fund_action_lines("withdrawal", m, amount), -amount
            elif kind == "turn":
                principal = min(amount, model[m]["loan"])
                rows = [Entry("savings", 100, "confirmed"), Entry("interest", 7, "confirmed")]
                rows += [Entry("principal", principal, "confirmed")] if principal else []
                lines = turn_lines(m, rows)
                change.update(savings=100, loan=-principal, earnings=7)
            else:
                if not posted:
                    continue
                entry_id, undo = posted.pop()
                reverse(s, entry_id, reason="test", created_by="test")
                for key in ("savings", "loan"):
                    model[undo["member"]][key] -= undo[key]
                earnings -= undo["earnings"]
                continue
            entry = post(s, group_id, lines, key=f"k{n}", kind=kind, created_by="test")
            posted.append((entry.id, {**change, "member": m}))
            model[m]["savings"] += change["savings"]
            model[m]["loan"] += change["loan"]
            earnings += change["earnings"]
        s.commit()
        everyone = positions(s, group_id)
        for m in members:
            got = everyone.get(m)
            assert (got.savings_total if got else 0, got.loan if got else 0) == (model[m]["savings"], model[m]["loan"])
        totals = group_totals(s, group_id)
        assert totals.earnings == earnings
        assert totals.cash == totals.savings + totals.earnings - totals.loans_out    # the khata identity
        assert trial_balance(s, group_id).balanced and verify_chain(s, group_id).ok


def test_meeting_links_survive_on_the_entry(engine):
    group_id, (m,) = _group(engine, members=1)
    with scoped_session(engine, SYSTEM) as s:
        from app.models import Meeting
        meeting = Meeting(group_id=group_id, date=date(2026, 12, 1))
        s.add(meeting)
        s.flush()
        entry = post(s, group_id, _deposit(m, 100), key="k", kind="turn", created_by="t", meeting_id=meeting.id,
                     member_id=m)
        s.commit()
        assert (entry.meeting_id, entry.member_id) == (meeting.id, m) and verify_chain(s, group_id).ok
