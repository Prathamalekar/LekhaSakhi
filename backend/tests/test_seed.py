"""Demo data, tables and the database's own safety checks (seed.py, models.py, the first migration)."""

from datetime import date

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError, StatementError
from sqlmodel import Session, select

from app.core.database import SYSTEM, make_engine, scoped_session
from app.models import Event, Group, Meeting, Member, Transaction
from app.ledger.chain import verify_chain
from app.ledger.positions import group_totals, positions
from app.ledger.postings import fund_action_lines, post

from app.registry.bylaws import bylaws_on
from app.seed import reset_demo, seed_if_empty


@pytest.fixture
def engine(fresh_db):
    engine = make_engine(fresh_db)
    yield engine
    engine.dispose()


def _members(engine):
    """Each member's (savings, loan) by name, from the ledger."""
    with scoped_session(engine, SYSTEM) as s:
        group = s.exec(select(Group)).first()
        if group is None:
            return {}
        everyone = positions(s, group.id)
        return {m.name_roman: (everyone[m.id].savings_total, everyone[m.id].loan)
                for m in s.exec(select(Member)).all()}


def test_seed_loads_the_demo_group_once(engine):
    assert seed_if_empty(engine) is True
    assert seed_if_empty(engine) is False      # second start: data kept
    members = _members(engine)
    assert len(members) == 10
    assert members["Sunita"] == (2400, 5000) and members["Kamla"] == (2000, 3000)
    with scoped_session(engine, SYSTEM) as s:
        group = s.exec(select(Group)).one()
        totals = group_totals(s, group.id)
        assert verify_chain(s, group.id).ok
        rules = bylaws_on(s, group.id, date(2026, 12, 9)).rules
    assert (group.name, rules.compulsory_savings, rules.loan_interest_percent_per_month) == (
        "Jai Maa Durga SHG", 100, 1)
    assert (totals.savings, totals.earnings, totals.loans_out, totals.cash) == (22500, 4500, 19000, 8000)


def test_reset_demo_restores_the_seed(engine):
    seed_if_empty(engine)
    with scoped_session(engine, SYSTEM) as s:
        group = s.exec(select(Group)).one()
        sunita = s.exec(select(Member).where(Member.name_roman == "Sunita")).one()
        post(s, group.id, fund_action_lines("deposit", sunita.id, 7599), key="test", kind="deposit", created_by="t")
        s.commit()
    assert _members(engine)["Sunita"] == (9999, 5000)
    reset_demo(engine)
    assert _members(engine)["Sunita"] == (2400, 5000)


def test_reset_without_demo_leaves_the_app_empty(engine):
    seed_if_empty(engine)
    reset_demo(engine, with_demo=False)
    assert _members(engine) == {}


def _meeting(engine):
    seed_if_empty(engine)
    with Session(engine) as s:
        group = s.exec(select(Group)).one()
        member = s.exec(select(Member)).first()
        meeting = Meeting(group_id=group.id, date=date(2026, 11, 29))
        s.add(meeting)
        s.commit()
        return meeting.id, member.id


def test_fractional_rupees_never_reach_the_database(engine):
    meeting_id, member_id = _meeting(engine)
    with Session(engine) as s:
        s.add(Transaction(meeting_id=meeting_id, member_id=member_id, type="savings", amount=100.5))
        with pytest.raises(StatementError, match="whole rupees"):
            s.commit()


def test_database_refuses_negative_rupees(engine):
    meeting_id, member_id = _meeting(engine)
    with engine.begin() as conn, pytest.raises(IntegrityError, match="amount_whole_rupees"):
        conn.execute(text('INSERT INTO "transaction" (id, meeting_id, member_id, type, amount, status, source, created_at) '
                          "VALUES ('01JZZZZZZZZZZZZZZZZZZZZZZZ', :meeting, :member, 'savings', -100, 'pending', "
                          "'browser', now())"), {"meeting": meeting_id, "member": member_id})


def test_event_history_is_append_only(engine):
    meeting_id, member_id = _meeting(engine)
    with Session(engine) as s:       # as the owner: the trigger refuses
        event = Event(meeting_id=meeting_id, member_id=member_id, kind="heard", detail="{}")
        s.add(event)
        s.commit()
        event.kind = "confirmed"
        s.add(event)
        with pytest.raises(DBAPIError, match="append-only"):
            s.commit()
        s.rollback()
        s.delete(s.get(Event, event.id))
        with pytest.raises(DBAPIError, match="append-only"):
            s.commit()
    with scoped_session(engine, SYSTEM) as s:   # as the app: not even allowed to try
        with pytest.raises(DBAPIError, match="permission denied"):
            s.execute(text("UPDATE event SET kind = 'confirmed'"))
