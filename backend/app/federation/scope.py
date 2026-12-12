"""What a VO or CLF may read: itself and the groups under it, through a session of their own.

A person's own session sees only the groups where she holds a role (core.database.scope_for), so a
VO's office bearer cannot read her SHGs' rows there. After routes/access.py has checked her rule in
the VO, `federation_session` opens a second session limited to the VO and the groups under it (a
CLF: its VOs and their SHGs), still as the app role under row-level security. The federation's
functions use it to give totals; they never hand back a member's name or balance.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from ..core.database import SYSTEM, Scope, scoped_session
from ..core.errors import api_error
from ..models import Group

FEDERATION_KINDS = ("vo", "clf")


def under(engine: Engine, group_id: str) -> list[Group]:
    """The groups under this one, two levels deep (a CLF's VOs and their SHGs), active or not.
    Read with the system scope: only ids, names, kinds and parents leave this function."""
    with scoped_session(engine, SYSTEM) as session:
        found: list[Group] = []
        level = [group_id]
        for _ in range(2):
            rows = list(session.exec(select(Group).where(Group.parent_id.in_(level))  # type: ignore[union-attr]
                                     .order_by(Group.name, Group.id)).all())
            found += rows
            level = [g.id for g in rows]
            if not level:
                break
        for g in found:
            session.expunge(g)
        return found


@contextmanager
def federation_session(engine: Engine, group_id: str) -> Iterator[Session]:
    """A session limited to this VO or CLF and the groups under it. Call it only after the route's
    rule passed in `group_id`."""
    with scoped_session(engine, SYSTEM) as session:
        group = session.get(Group, group_id)
        kind = group.kind if group is not None else None
    if kind not in FEDERATION_KINDS:
        raise api_error("not_a_federation", "federation_not_found", 404)
    ids = (group_id, *(g.id for g in under(engine, group_id)))
    with scoped_session(engine, Scope(group_ids=ids)) as session:
        yield session
