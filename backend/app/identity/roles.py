"""People and their roles, and the one permission check: `can`.

Office bearers (president, secretary, treasurer) are the only people who sign money and
meetings. A role is never deleted: ending it stamps `ended_at`, so who held it when stays known.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlmodel import Session, select

from ..core.errors import fail
from ..core.phrases import Line
from ..core.time import now
from .current import Person
from .models import Passkey, PersonRecord, Role

OFFICE_BEARER_ROLES = ("president", "secretary", "treasurer")
ROLES = (*OFFICE_BEARER_ROLES, "bookkeeper", "crp", "member")

# What each role may do. "sign" is only ever an office bearer's: no other role, and not the
# development user, can sign money or a meeting. Everything else the development user may do.
PERMISSIONS: dict[str, frozenset[str]] = {
    "sign": frozenset(OFFICE_BEARER_ROLES),
    "run_meeting": frozenset({*OFFICE_BEARER_ROLES, "bookkeeper", "crp"}),   # money still needs the office bearers
    "manage_people": frozenset({"bookkeeper", "crp", *OFFICE_BEARER_ROLES}),
    # Everyone's money: the books, each member's balance and loans, bank rows. Never a member's,
    # except her own (routes.access).
    "see_books": frozenset({*OFFICE_BEARER_ROLES, "bookkeeper", "crp"}),
    "read_group": frozenset(ROLES),
}
ADMIN_MAY_NOT = frozenset({"sign"})


def register_person(session: Session, name: str, phone: str | None = None) -> PersonRecord:
    """Create a person who can sign in or sign. One person can belong to several groups."""
    clean = " ".join(name.split())
    if not clean:
        fail("name_required", "person_name_required", 422)
    person = PersonRecord(name=clean, phone=(phone or "").strip() or None)
    session.add(person)
    session.flush()
    return person


def _active(session: Session, group_id: str):
    return select(Role).where(Role.group_id == group_id, Role.ended_at.is_(None))  # type: ignore[union-attr]


def grant_role(session: Session, person_id: str, group_id: str, role: str, *, granted_by: str,
               member_id: str | None = None, resolution: str = "") -> Role:
    """Give a person a role. An office-bearer post has one holder: the previous one's role ends."""
    if role not in ROLES:
        fail("unknown_role", "role_unknown", 422)
    if session.get(PersonRecord, person_id) is None:
        fail("unknown_person", "person_unknown", 404)
    if role in OFFICE_BEARER_ROLES:
        for old in session.exec(_active(session, group_id).where(Role.role == role)).all():
            end_role(session, old, ended_by=granted_by)
        holds_other = session.exec(_active(session, group_id).where(
            Role.person_id == person_id, Role.role.in_(OFFICE_BEARER_ROLES))).first()  # type: ignore[attr-defined]
        if holds_other is not None:
            fail("one_post_each", "role_one_post_each", 409)
    row = Role(person_id=person_id, group_id=group_id, role=role, member_id=member_id,
               resolution=resolution.strip(), granted_by=granted_by)
    session.add(row)
    session.flush()
    return row


def end_role(session: Session, role: Role, *, ended_by: str) -> Role:
    role.ended_at = now()
    session.add(role)
    session.flush()
    return role


def roles_of(session: Session, person_id: str, group_id: str) -> set[str]:
    rows = session.exec(_active(session, group_id).where(Role.person_id == person_id)).all()
    return {r.role for r in rows}


def own_members(session: Session, person_id: str, group_id: str) -> set[str]:
    """The member records this person is, in this group (through her roles held today)."""
    rows = session.exec(_active(session, group_id).where(Role.person_id == person_id,
                                                         Role.member_id.is_not(None))).all()  # type: ignore[union-attr]
    return {r.member_id for r in rows if r.member_id}


def can(session: Session, person: Person, action: str, group_id: str) -> bool:
    """May this person do this in this group? The single permission check every route calls."""
    allowed = PERMISSIONS.get(action)
    if allowed is None:
        raise ValueError(f"unknown action {action!r}")
    if person.admin:
        return action not in ADMIN_MAY_NOT
    return bool(roles_of(session, person.id, group_id) & allowed)


def require(session: Session, person: Person, action: str, group_id: str) -> None:
    if not can(session, person, action, group_id):
        fail("not_allowed", "not_allowed", 403)


@dataclass(frozen=True)
class OfficeBearer:
    role: str
    person_id: str
    name: str
    member_id: str | None
    has_passkey: bool
    since: datetime | None = None       # when the role began


SIGNING_ORDER = (*OFFICE_BEARER_ROLES, "crp")


def signers(session: Session, group_id: str, roles: tuple[str, ...] | list[str] = OFFICE_BEARER_ROLES) -> list[OfficeBearer]:
    """Today's holders of these roles: office bearers first (president, secretary, treasurer), then CRPs."""
    rows = session.exec(_active(session, group_id).where(Role.role.in_(tuple(roles)))).all()  # type: ignore[attr-defined]
    out = []
    order = {r: i for i, r in enumerate(SIGNING_ORDER)}
    for r in sorted(rows, key=lambda r: (order.get(r.role, len(order)), r.started_at)):
        person = session.get(PersonRecord, r.person_id)
        keys = session.exec(select(Passkey).where(Passkey.person_id == r.person_id,
                                                  Passkey.revoked_at.is_(None))).first()  # type: ignore[union-attr]
        out.append(OfficeBearer(r.role, r.person_id, person.name if person else "", r.member_id, keys is not None,
                                r.started_at))
    return out


def office_bearers(session: Session, group_id: str) -> list[OfficeBearer]:
    """The group's office bearers today, in the order president, secretary, treasurer."""
    return signers(session, group_id, OFFICE_BEARER_ROLES)


def signing_role(session: Session, person_id: str, group_id: str, allowed: tuple[str, ...] | list[str]) -> str | None:
    """The role through which this person may sign, among the allowed ones (an office bearer first)."""
    held = roles_of(session, person_id, group_id) & set(allowed)
    return next((r for r in SIGNING_ORDER if r in held), next(iter(held), None))


def office_bearer_role(session: Session, person_id: str, group_id: str) -> str | None:
    roles = roles_of(session, person_id, group_id) & set(OFFICE_BEARER_ROLES)
    return next(iter(roles), None)


def person_for_member(session: Session, group_id: str, member_id: str) -> PersonRecord | None:
    """The person a member already is (from any role, ended or not), so she keeps her passkeys."""
    row = session.exec(select(Role).where(Role.group_id == group_id, Role.member_id == member_id)
                       .order_by(Role.started_at.desc())).first()  # type: ignore[attr-defined]
    return session.get(PersonRecord, row.person_id) if row else None


def reason_line(text: str) -> Line:
    """A free-text reason, to drop into a spoken phrase as it was said."""
    clean = " ".join(text.split())
    return Line(clean, clean)


def appoint_office_bearers(session: Session, group_id: str, members_by_role: dict[str, str], *,
                           granted_by: str, resolution: str = "") -> list[OfficeBearer]:
    """Make three different members the group's president, secretary and treasurer.

    Each becomes a person (once) linked to her member record. The current holders' roles end
    first, so posts can be swapped. Once any office bearer has a passkey, a change needs the
    office bearers' own approval (approvals, kind "office_bearers"); this function does the
    change itself and leaves that check to its caller.
    """
    from ..models import Member

    if set(members_by_role) != set(OFFICE_BEARER_ROLES):
        fail("three_posts", "office_bearers_three", 422)
    if len(set(members_by_role.values())) != len(OFFICE_BEARER_ROLES):
        fail("one_post_each", "role_one_post_each", 409)
    members = {}
    for role, member_id in members_by_role.items():
        member = session.get(Member, member_id)
        if member is None or member.group_id != group_id:
            fail("unknown_member", "assistant_unknown_member", 422)
        members[role] = member
    for old in session.exec(_active(session, group_id).where(Role.role.in_(OFFICE_BEARER_ROLES))).all():  # type: ignore[attr-defined]
        end_role(session, old, ended_by=granted_by)
    for role in OFFICE_BEARER_ROLES:
        member = members[role]
        person = person_for_member(session, group_id, member.id) or register_person(session, member.name_roman)
        grant_role(session, person.id, group_id, role, granted_by=granted_by, member_id=member.id,
                   resolution=resolution)
    return office_bearers(session, group_id)


def office_bearers_locked(session: Session, group_id: str) -> bool:
    """True once an office bearer has a passkey: from then on only they can change the posts."""
    return any(ob.has_passkey for ob in office_bearers(session, group_id))
