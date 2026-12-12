"""Migrations, row-level security, the audit log and the sign-in skeleton, against PostgreSQL."""

from datetime import date

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlmodel import Session, SQLModel, select

from app.core.audit import audit
from app.registry.bylaws import set_bylaws
from app.core.database import SYSTEM, Scope, alembic_config, make_engine, migrate, scope_for, scoped_session
from app.core.settings import Settings
from app.identity import DEV_PERSON, Person, current_person
from app.identity.roles import grant_role, register_person
from app.main import create_app
from app.models import Event, Group, Meeting, Member, Transaction


@pytest.fixture
def engine(fresh_db):
    engine = make_engine(fresh_db)
    yield engine
    engine.dispose()


def _two_groups(engine) -> tuple[str, str]:
    """Two groups, each with a member, a meeting, a payment and an event. Written as the owner."""
    ids = []
    with Session(engine) as s:
        for name in ("Asha SHG", "Pragati SHG"):
            group = Group(name=name)
            s.add(group)
            s.flush()                # group refers to itself (parent_id): write it before its rows
            set_bylaws(s, group.id, {}, effective_from=date(2026, 1, 1), resolution="test", set_by="test")
            member = Member(group_id=group.id, name_roman=f"{name} didi", name_devanagari="दीदी")
            meeting = Meeting(group_id=group.id, date=date(2026, 12, 1))
            s.add_all([group, member, meeting])
            s.flush()
            s.add(Transaction(meeting_id=meeting.id, member_id=member.id, type="savings", amount=100))
            s.add(Event(meeting_id=meeting.id, member_id=member.id, kind="heard"))
            ids.append(group.id)
        s.add(Event(kind="system_note"))    # belongs to no meeting and no member
        s.commit()
    return ids[0], ids[1]


def _visible(engine, scope: Scope) -> dict[str, int]:
    with scoped_session(engine, scope) as s:
        return {model.__tablename__: len(s.exec(select(model)).all())
                for model in (Group, Member, Meeting, Transaction, Event)}


# Row-level security
def test_a_scope_sees_only_its_own_groups(engine):
    asha, _ = _two_groups(engine)
    assert _visible(engine, Scope(group_ids=(asha,))) == {
        "group": 1, "member": 1, "meeting": 1, "transaction": 1, "event": 1}
    with scoped_session(engine, Scope(group_ids=(asha,))) as s:
        assert s.exec(select(Group)).one().id == asha


def test_every_group_scope_sees_everything(engine):
    _two_groups(engine)
    assert _visible(engine, SYSTEM) == {"group": 2, "member": 2, "meeting": 2, "transaction": 2, "event": 3}


def test_no_scope_sees_nothing(engine):
    _two_groups(engine)
    assert set(_visible(engine, Scope()).values()) == {0}


def test_a_scope_cannot_write_into_another_group(engine):
    asha, pragati = _two_groups(engine)
    with scoped_session(engine, Scope(group_ids=(asha,))) as s:
        s.add(Member(group_id=pragati, name_roman="Intruder", name_devanagari="x"))
        with pytest.raises(DBAPIError, match="row-level security"):
            s.commit()


def test_the_scope_does_not_outlive_its_transaction(engine):
    with scoped_session(engine, SYSTEM) as s:
        s.execute(text("SELECT 1"))
        s.commit()
    with engine.connect() as conn:          # the same pooled connection, used without a scope
        assert conn.execute(text("SELECT current_setting('app.group_ids', true)")).scalar() in (None, "")
        assert conn.execute(text("SELECT current_user")).scalar() != "lekhasakhi_app"


def test_through_the_api_a_person_sees_only_their_groups(fresh_db, owner_engine):
    _, pragati = _two_groups(owner_engine)
    app = create_app(Settings(database_url=fresh_db, dev_sign_in=True))
    with TestClient(app) as c:
        assert c.get("/api/group").status_code == 200                       # the dev user sees every group
        app.dependency_overrides[current_person] = lambda: Person(id="p1", name="Other", group_ids=("NONE",))
        r = c.get("/api/group")
        assert (r.status_code, r.json()["error"]["code"]) == (404, "no_group")
        with Session(owner_engine) as s:          # her bookkeeper's role in Pragati lets her read its group
            keeper = register_person(s, "Pragati")
            grant_role(s, keeper.id, pragati, "bookkeeper", granted_by="test")
            s.commit()
            keeper_id = keeper.id
        app.dependency_overrides[current_person] = lambda: Person(id=keeper_id, name="Pragati", group_ids=(pragati,))
        assert c.get("/api/group").json()["name"] == "Pragati SHG"


# Sign-in
SIGN_IN = {("POST", "/api/sessions"), ("POST", "/api/sessions/challenge"), ("POST", "/api/sessions/refresh"),
           ("POST", "/api/sessions/end"), ("POST", "/api/enrolments/redeem")}


def test_every_route_but_health_and_sign_in_asks_who_is_calling(fresh_db):
    """With sign-in refusing everyone, every /api route but health and sign-in must refuse too.
    The sign-in routes make the token (or bind the phone that will), so they cannot need one;
    without a phone's proof or an enrolment code they refuse."""
    app = create_app(Settings(database_url=fresh_db, dev_sign_in=True))

    def nobody():
        raise HTTPException(status_code=401, detail="not signed in")

    app.dependency_overrides[current_person] = nobody
    with TestClient(app) as c:
        documented = [(method.upper(), path.replace("{", "").replace("}", ""))
                      for path, ops in app.openapi()["paths"].items() for method in ops]
        assert len(documented) > 20 and all(p.startswith("/api/v1/") for _, p in documented)
        calls = documented + [(m, p.replace("/api/v1/", "/api/", 1)) for m, p in documented]   # and the web app's
        answers = {(m, p): c.request(m, p, json={}).status_code for m, p in calls}
    open_calls = sorted(call for call, status in answers.items() if status != 401)
    expected = {("GET", "/api/health"), *SIGN_IN} - {("POST", "/api/sessions/end")}
    assert open_calls == sorted(expected | {(m, p.replace("/api/", "/api/v1/", 1)) for m, p in expected})
    assert all(answers[call] >= 400 for call in SIGN_IN)


def test_the_development_user_sees_every_group():
    assert DEV_PERSON.all_groups and scope_for(DEV_PERSON) == SYSTEM
    assert scope_for(Person(id="x", name="x", group_ids=("A", "B"))).setting() == "A,B"


# Audit log
def test_every_write_request_leaves_an_audit_row(fresh_db, owner_engine):
    with TestClient(create_app(Settings(database_url=fresh_db, dev_sign_in=True))) as c:
        c.get("/api/meetings")                                                # a read: not audited
        assert c.post("/api/demo/reset", json={"with_demo": True}).status_code == 200
    with owner_engine.connect() as conn:
        rows = conn.execute(text("SELECT kind, actor, target, detail FROM audit_log")).all()
    assert [(r.kind, r.actor, r.target) for r in rows] == [("api_write", "dev-local", "/api/demo/reset")]
    assert '"status": 200' in rows[0].detail and "₹" not in rows[0].detail


def test_the_audit_log_is_append_only_and_write_only_for_the_app(engine):
    with scoped_session(engine, SYSTEM) as s:
        audit(s, "test", "dev-local", "somewhere", {"n": 1})
        s.commit()
        with pytest.raises(DBAPIError, match="permission denied"):
            s.execute(text("SELECT * FROM audit_log"))
    with engine.begin() as conn, pytest.raises(DBAPIError, match="append-only"):
        conn.execute(text("DELETE FROM audit_log"))


# Migrations
def test_the_models_match_the_migrations(database_url, owner_engine):
    with owner_engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn, opts={"compare_type": True}), SQLModel.metadata)
    assert diff == []


def test_migrations_run_down_and_up_again(database_url, owner_engine):
    command.downgrade(alembic_config(database_url), "base")
    with owner_engine.connect() as conn:
        tables = conn.execute(text("SELECT count(*) FROM pg_tables WHERE schemaname = 'public' "
                                   "AND tablename <> 'alembic_version'")).scalar()
    assert tables == 0
    migrate(database_url)
    with owner_engine.connect() as conn:
        head = ScriptDirectory.from_config(alembic_config(database_url)).get_current_head()
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == head
        assert conn.execute(text("SELECT relforcerowsecurity FROM pg_class WHERE relname = 'transaction'")).scalar()
