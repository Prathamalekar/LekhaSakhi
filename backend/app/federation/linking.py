"""Linking a group to its federation from the app: an SHG to its VO, a VO to its CLF.

Neither side can see the other's rows before they are linked (row-level security), so the VO's
people make a one-time code (`make_link_code`) and tell it to the SHG; the SHG's people manager enters
it (`check_link_code` reads back "<SHG> ko <VO> se jodein?") and the link is made after her "haan"
(`link_with_code`). Codes work as enrolment codes do:

- 8 digits, shown once; only the hash is stored. One use, for 48 hours.
- A wrong code matches no row, so it counts a try against every open code; at 5 tries a code is dead.

After linking the VO sees the SHG in its totals (federation.scope), never a member's name or balance.
"""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta

from sqlalchemy import update
from sqlmodel import Session, select

from ..core.audit import audit
from ..core.errors import api_error, fail
from ..core.hashing import sha256_hex
from ..core.phrases import Line, count_line, say
from ..core.time import now
from ..models import Group
from ..registry.shg_vo_clf import PARENT_KIND, link_to_federation
from ..voice.parse.intents import yes_no
from .models import LinkCode
from .scope import FEDERATION_KINDS

CODE_DIGITS = 8
LIFETIME = timedelta(hours=48)
MAX_TRIES = 5


def code_hash(code: str) -> str:
    return sha256_hex(f"lekhasakhi:federation-link:{code}".encode())


def _open(at: datetime):
    return (LinkCode.used_at.is_(None), LinkCode.expires_at > at, LinkCode.tries < MAX_TRIES)  # type: ignore[union-attr]


def _name(group: Group) -> Line:
    return Line(group.name, group.name)


def make_link_code(session: Session, federation: Group, *, by: str) -> tuple[LinkCode, str, Line]:
    """A new code for this VO or CLF. Returns the row, the code (shown once) and the line to say."""
    if federation.kind not in FEDERATION_KINDS:
        raise api_error("not_a_federation", "federation_not_found", 404)
    at = now()
    while True:                 # two open codes never share a hash
        code = f"{secrets.randbelow(10 ** CODE_DIGITS):0{CODE_DIGITS}d}"
        hashed = code_hash(code)
        if session.exec(select(LinkCode.id).where(LinkCode.code_hash == hashed, *_open(at))).first() is None:
            break
    row = LinkCode(group_id=federation.id, code_hash=hashed, created_by=by, created_at=at, expires_at=at + LIFETIME)
    session.add(row)
    session.flush()
    audit(session, "federation_link_code_made", by, federation.id, {"code_id": row.id})
    spoken = Line(" ".join(code), code)
    hours = int(LIFETIME.total_seconds() // 3600)
    return row, code, say("federation_code_made", code=spoken, hours=count_line(hours))


def count_wrong_try(session: Session) -> None:
    """A code that matched nothing: one try against every open code. The caller commits it."""
    session.execute(update(LinkCode).where(*_open(now())).values(tries=LinkCode.tries + 1))


def _redeemable(system: Session, code: str, child: Group) -> tuple[LinkCode, Group]:
    """The open code and the federation it names, for this child. A wrong code raises
    `federation_code_wrong`: the caller then calls `count_wrong_try` and commits."""
    digits = "".join(ch for ch in (code or "") if ch.isdigit())
    row = system.exec(select(LinkCode).where(LinkCode.code_hash == code_hash(digits))
                      .order_by(LinkCode.created_at.desc()).limit(1).with_for_update()).first()  # type: ignore[attr-defined]
    if len(digits) != CODE_DIGITS or row is None:
        raise api_error("federation_code_wrong", "federation_code_wrong", 401)
    if row.used_at is not None:
        fail("federation_code_used", "federation_code_used", 409)
    if row.tries >= MAX_TRIES:
        fail("federation_code_locked", "federation_code_locked", 403)
    if row.expires_at <= now():
        fail("federation_code_expired", "federation_code_expired", 410)
    parent = system.get(Group, row.group_id)
    if parent is None or PARENT_KIND.get(child.kind) != parent.kind:
        fail("federation_kind", "federation_kind", 422)
    return row, parent


def check_link_code(system: Session, code: str, child: Group) -> tuple[Group, Line]:
    """The federation a code names, and the read-back. Nothing changes yet."""
    _row, parent = _redeemable(system, code, child)
    return parent, say("federation_link_readback", child=_name(child), parent=_name(parent))


def link_with_code(system: Session, code: str, child: Group, said: str, *, by: str) -> tuple[str, Group, Line]:
    """Her answer to the read-back: linked | dropped | unclear. Only "haan" links."""
    row, parent = _redeemable(system, code, child)
    answer = yes_no(said or "")
    if answer is None:
        return "unclear", parent, say("federation_link_readback", child=_name(child), parent=_name(parent))
    if answer == "no":
        return "dropped", parent, say("federation_link_dropped")
    link_to_federation(system, child, parent, linked_by=by)
    row.used_at, row.used_by_group = now(), child.id
    system.add(row)
    system.flush()
    audit(system, "group_linked", by, child.id, {"parent": parent.id, "code_id": row.id})
    return "linked", parent, say("federation_linked", child=_name(child), parent=_name(parent))
