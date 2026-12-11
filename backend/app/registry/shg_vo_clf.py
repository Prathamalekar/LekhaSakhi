"""Community organisation profiles: SHGs, VOs and CLFs, shaped like LokOS's CBO profile.

    draft ──submit_for_approval──▶ uploaded ──record_lokos_code──▶ approved
                                       └──────record_block_rejection──▶ rejected ──(fix, submit)──▶ uploaded

A profile is never overwritten: each save is a new version in `group_version`. LokOS's required
fields are checked when the profile is created and again before it goes to the block; the place
must be a known LGD code at the right level for the kind. A LokOS code is unique, and changing
one already recorded needs an admin (and leaves an audit row, written by the route).
"""

from __future__ import annotations

import json
from datetime import date
from typing import Any

from sqlmodel import Session, select

from ..core.errors import api_error, fail
from ..core.hashing import canonical_json
from ..core.time import today
from .locations import check_place
from .models import BankAccount, Group, GroupVersion, Member

KINDS = ("shg", "vo", "clf")
SHG_TYPES = ("new", "revived", "pre_nrlm")
PROMOTERS = ("srlm", "ngo", "bank", "government", "other")
STATUSES = ("active", "inactive", "closed")
DRAFT, UPLOADED, APPROVED, REJECTED = "draft", "uploaded", "approved", "rejected"
PARENT_KIND = {"shg": "vo", "vo": "clf"}
# The profile fields a version keeps (and an update may change).
PROFILE_FIELDS = ("name", "kind", "shg_type", "special_tags", "formation_date", "promoted_by", "status",
                  "system_tag", "address", "lgd_code", "parent_id", "lokos_code", "lokos_code_on",
                  "approval_state", "approval_note")
EDITABLE = ("name", "shg_type", "special_tags", "formation_date", "promoted_by", "status", "system_tag",
            "address", "lgd_code")


def profile_of(group: Group) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name in PROFILE_FIELDS:
        value = getattr(group, name)
        if name == "special_tags":
            value = json.loads(value or "[]")
        elif isinstance(value, date):
            value = value.isoformat()
        out[name] = value
    return out


def _keep_version(session: Session, group: Group, *, changed_by: str, reason: str) -> None:
    session.add(GroupVersion(group_id=group.id, version=group.version,
                             profile=canonical_json(profile_of(group)).decode("utf-8"),
                             reason=" ".join(reason.split())[:300], changed_by=changed_by))
    session.flush()


def versions(session: Session, group_id: str) -> list[GroupVersion]:
    return list(session.exec(select(GroupVersion).where(GroupVersion.group_id == group_id)
                             .order_by(GroupVersion.version)).all())


def get_group(session: Session, group_id: str) -> Group:
    group = session.get(Group, group_id)
    if group is None:
        raise api_error("unknown_group", "group_unknown", 404)
    return group


def missing_fields(session: Session, group: Group) -> list[str]:
    """LokOS's required profile fields that are still empty (the place is checked separately)."""
    needed = ["name", "formation_date", "promoted_by", "address", "lgd_code"]
    if group.kind == "shg":
        needed.append("shg_type")
    return [f for f in needed if not getattr(group, f)]


def _check(session: Session, values: dict[str, Any], kind: str) -> None:
    if "name" in values and not " ".join(str(values["name"] or "").split()):
        fail("name_required", "group_name_required", 422)
    if values.get("shg_type") is not None and values["shg_type"] not in SHG_TYPES:
        fail("profile_value", "profile_value", 422)
    if values.get("promoted_by") is not None and values["promoted_by"] not in PROMOTERS:
        fail("profile_value", "profile_value", 422)
    if values.get("status") is not None and values["status"] not in STATUSES:
        fail("profile_value", "profile_value", 422)
    tags = values.get("special_tags")
    if tags is not None and (not isinstance(tags, list) or not all(isinstance(t, str) and t for t in tags)):
        fail("profile_value", "profile_value", 422)
    formed = values.get("formation_date")
    if formed is not None and formed > today():
        fail("profile_value", "profile_value", 422)
    if values.get("lgd_code") is not None:
        check_place(session, values["lgd_code"], kind)


def _apply(group: Group, values: dict[str, Any]) -> None:
    for name, value in values.items():
        if name == "special_tags":
            value = json.dumps(sorted(set(value)), ensure_ascii=False)
        elif name in ("name", "address", "system_tag") and isinstance(value, str):
            value = " ".join(value.split()) or (None if name == "system_tag" else "")
        setattr(group, name, value)


def create_group(session: Session, values: dict[str, Any], *, kind: str = "shg", created_by: str,
                 require_complete: bool = True) -> Group:
    """A new profile in draft. LokOS's required fields and a valid LGD place are checked.
    `require_complete=False` is only for the first-run setup screen, which asks for a name first."""
    if kind not in KINDS:
        fail("profile_value", "profile_value", 422)
    unknown = set(values) - set(EDITABLE)
    if unknown:
        fail("profile_value", "profile_value", 422)
    _check(session, values, kind)
    group = Group(name="", kind=kind)
    _apply(group, values)
    if require_complete and missing_fields(session, group):
        fail("profile_incomplete", "profile_incomplete", 422)
    session.add(group)
    session.flush()
    _keep_version(session, group, changed_by=created_by, reason="created")
    return group


def update_group(session: Session, group: Group, changes: dict[str, Any], *, changed_by: str,
                 reason: str = "") -> Group:
    """Change a profile: a new version, the old one kept. A profile with the block goes back to
    draft when it changes, so the block sees the new version."""
    unknown = set(changes) - set(EDITABLE)
    if unknown:
        fail("profile_value", "profile_value", 422)
    _check(session, changes, group.kind)
    before = profile_of(group)
    _apply(group, changes)
    if profile_of(group) == before:
        return group
    if group.approval_state == UPLOADED:
        group.approval_state = DRAFT
    group.version += 1
    session.add(group)
    session.flush()
    _keep_version(session, group, changed_by=changed_by, reason=reason)
    return group


def _state(session: Session, group: Group, state: str, *, changed_by: str, reason: str, note: str = "") -> Group:
    group.approval_state, group.approval_note = state, note
    group.version += 1
    session.add(group)
    session.flush()
    _keep_version(session, group, changed_by=changed_by, reason=reason)
    return group


def submit_for_approval(session: Session, group: Group, *, submitted_by: str) -> Group:
    """Mark the profile ready for the block (LokOS's "uploaded"). It must be complete: LokOS's
    fields, a valid place, a primary bank account and, for an SHG, three office bearers."""
    from ..identity.roles import office_bearers

    if group.approval_state not in (DRAFT, REJECTED):
        fail("not_draft", "profile_not_draft", 409)
    missing = missing_fields(session, group)
    if group.lgd_code:
        check_place(session, group.lgd_code, group.kind)
    primary = session.exec(select(BankAccount).where(BankAccount.group_id == group.id,
                                                     BankAccount.member_id.is_(None),  # type: ignore[union-attr]
                                                     BankAccount.is_primary == True,  # noqa: E712
                                                     BankAccount.closed_at.is_(None))).first()  # type: ignore[union-attr]
    if primary is None:
        missing.append("bank_account")
    if group.kind == "shg" and len(office_bearers(session, group.id)) < 3:
        missing.append("office_bearers")
    if missing:
        fail("profile_incomplete", "profile_incomplete", 422)
    return _state(session, group, UPLOADED, changed_by=submitted_by, reason="submitted to the block")


def record_block_rejection(session: Session, group: Group, note: str, *, recorded_by: str) -> Group:
    if group.approval_state != UPLOADED:
        fail("not_uploaded", "profile_not_uploaded", 409)
    clean = " ".join(note.split())[:300]
    if not clean:
        fail("reason_required", "profile_reason_required", 422)
    return _state(session, group, REJECTED, changed_by=recorded_by, reason="rejected by the block", note=clean)


def _clean_code(code: str) -> str:
    clean = "".join(code.split()).upper()
    if not clean or len(clean) > 40 or not clean.replace("-", "").replace("/", "").isalnum():
        fail("lokos_code_bad", "lokos_code_bad", 422)
    return clean


def record_lokos_code(session: Session, target: Group | Member, code: str, on: date, *, recorded_by: str,
                      admin: bool = False) -> Group | Member:
    """Link a group or a member to its LokOS code. Unique. Changing a recorded code needs an admin.
    For a group it also records the block's approval; a member's code needs her group approved."""
    clean = _clean_code(code)
    table = type(target)
    other = session.exec(select(table).where(table.lokos_code == clean, table.id != target.id)).first()  # type: ignore[attr-defined]
    if other is not None:
        fail("lokos_code_taken", "lokos_code_taken", 409)
    if target.lokos_code is not None and target.lokos_code != clean and not admin:
        fail("lokos_code_locked", "lokos_code_locked", 403)
    if isinstance(target, Group):
        if target.lokos_code is None and target.approval_state != UPLOADED:
            fail("not_uploaded", "profile_not_uploaded", 409)
        target.lokos_code, target.lokos_code_on = clean, on
        return _state(session, target, APPROVED, changed_by=recorded_by, reason="LokOS code recorded")
    group = get_group(session, target.group_id)
    if group.approval_state != APPROVED:
        fail("group_not_approved", "lokos_group_not_approved", 409)
    target.lokos_code, target.lokos_code_on = clean, on
    session.add(target)
    session.flush()
    return target


def link_to_federation(session: Session, child: Group, parent: Group, *, linked_by: str) -> Group:
    """Attach an SHG to its VO, or a VO to its CLF. Both must be active."""
    if PARENT_KIND.get(child.kind) != parent.kind:
        fail("federation_kind", "federation_kind", 422)
    if child.status != "active" or parent.status != "active":
        fail("federation_inactive", "federation_inactive", 409)
    if child.parent_id == parent.id:
        return child
    child.parent_id = parent.id
    child.version += 1
    session.add(child)
    session.flush()
    _keep_version(session, child, changed_by=linked_by, reason=f"linked to {parent.kind} {parent.id}")
    return child
