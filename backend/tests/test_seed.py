"""Demo data, tables and the database's own safety checks (seed.py, db.py, models.py)."""

import pytest
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.db import make_engine
from app.models import Event, Group, Meeting, Member, Transaction
from app.seed import reset_demo, seed_if_empty


@pytest.fixture
def engine(tmp_path):
    return make_engine(f"sqlite:///{tmp_path / 'test.db'}")


def _members(engine):
    with Session(engine) as s:
        return {m.name_roman: m for m in s.exec(select(Member)).all()}


def test_seed_loads_the_demo_group_once(engine):
    assert seed_if_empty(engine) is True
    assert seed_if_empty(engine) is False      # second start: data kept
    members = _members(engine)
    assert len(members) == 10
    assert (members["Sunita"].savings_total, members["Sunita"].loan_principal) == (2400, 5000)
    assert (members["Kamla"].savings_total, members["Kamla"].loan_principal) == (2000, 3000)
    with Session(engine) as s:
        group = s.exec(select(Group)).one()
    assert (group.name, group.savings_per_meeting, group.interest_rate_percent_per_month) == (
        "Jai Maa Durga SHG", 100, 1)


def test_reset_demo_restores_the_seed(engine):
    seed_if_empty(engine)
    with Session(engine) as s:
        sunita = s.exec(select(Member).where(Member.name_roman == "Sunita")).one()
        sunita.savings_total = 9999
        s.add(sunita)
        s.commit()
    reset_demo(engine)
    assert _members(engine)["Sunita"].savings_total == 2400


def _meeting(engine):
    seed_if_empty(engine)
    with Session(engine) as s:
        group = s.exec(select(Group)).one()
        member = s.exec(select(Member)).first()
        meeting = Meeting(group_id=group.id, date=__import__("datetime").date(2026, 11, 29))
        s.add(meeting)
        s.commit()
        return meeting.id, member.id


def test_database_refuses_fractional_rupees(engine):
    meeting_id, member_id = _meeting(engine)
    with Session(engine) as s:
        s.add(Transaction(meeting_id=meeting_id, member_id=member_id, type="savings", amount=100.5))
        with pytest.raises(IntegrityError):
            s.commit()


def test_event_history_is_append_only(engine):
    meeting_id, member_id = _meeting(engine)
    with Session(engine) as s:
        event = Event(meeting_id=meeting_id, member_id=member_id, kind="heard", detail="{}")
        s.add(event)
        s.commit()
        event.kind = "confirmed"
        s.add(event)
        with pytest.raises(IntegrityError):
            s.commit()
        s.rollback()
        s.delete(s.get(Event, event.id))
        with pytest.raises(IntegrityError):
            s.commit()
