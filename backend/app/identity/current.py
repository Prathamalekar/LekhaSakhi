"""Who is asking: one dependency every /api route except health and sign-in depends on.

A phone signs in with its device key (identity.sessions) and sends `Authorization: Bearer
<access token>`. The person behind the token sees only the groups where she holds a role (and a
group phone's own group); core.database.scope_for limits the request to them.

With no token, the local development user answers while `DEV_SIGN_IN` is on (the default, so
`docker compose up` works from a fresh clone). Turn it off and every request needs a token.
The development user may do anything a role allows except sign (identity.roles.can).
"""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Request

from ..core.errors import api_error, fail


@dataclass(frozen=True)
class Person:
    id: str
    name: str
    all_groups: bool = False             # True only for the development user and system jobs
    group_ids: tuple[str, ...] = ()      # the groups this person belongs to
    admin: bool = False                  # may do anything a role allows, except sign (identity.roles)
    device_id: str | None = None         # the phone this request came from, when signed in
    device_kind: str | None = None       # personal | group_phone


DEV_PERSON = Person(id="dev-local", name="Local development user", all_groups=True, admin=True)


def bearer_token(request: Request) -> str | None:
    kind, _, token = request.headers.get("authorization", "").partition(" ")
    if kind.lower() != "bearer":
        return None
    return token.strip() or None


def person_from_token(engine, token: str) -> Person:
    """The person behind an access token. Looked up with the system scope, before hers exists."""
    from sqlmodel import select

    from ..core.database import SYSTEM, scoped_session
    from .models import PersonRecord, Role
    from .sessions import session_for_access

    with scoped_session(engine, SYSTEM) as session:
        row, device = session_for_access(session, token)
        record = session.get(PersonRecord, row.person_id)
        if record is None:
            raise api_error("sign_in_needed", "sign_in_needed", 401)
        groups = set(session.exec(select(Role.group_id).where(Role.person_id == record.id,
                                                              Role.ended_at.is_(None))).all())  # type: ignore[union-attr]
        if device.group_id:
            groups.add(device.group_id)
        return Person(id=record.id, name=record.name, group_ids=tuple(sorted(groups)),
                      device_id=device.id, device_kind=device.kind)


def current_person(request: Request) -> Person:
    """The person making this request: from her access token, or the development user."""
    token = bearer_token(request)
    if token is not None:
        person = person_from_token(request.app.state.engine, token)
    elif request.app.state.settings.dev_sign_in:
        person = DEV_PERSON
    else:
        fail("sign_in_needed", "sign_in_needed", 401)
    request.state.person = person        # read by the audit middleware
    return person
