"""Enrolment codes (S4): how a new phone is bound before anyone can sign in on it.

Binding a phone needs a signed-in people manager, so the first phone cannot bind itself. A
people manager (a CRP, the bookkeeper or an office bearer) makes an 8-digit code on the console
for one person and one kind of phone, and reads it to her. The new phone sends the code with its
public key and is bound as if the code's maker had bound it (identity.devices.bind_device).

- The code is shown once; only its hash is stored. It works once, for 15 minutes.
- A wrong code cannot be matched to any row, so every wrong try counts against every open code:
  after 5, an open code is dead and a new one is made. A guesser gets at most 5 tries at each
  code out of 100,000,000.
- The very first person on a new server gets her code from the operator's command, which can
  also make the first SHG in draft with her as its CRP (see `main` below).
"""

from __future__ import annotations

import argparse
import secrets
from datetime import datetime, timedelta

from sqlalchemy import update
from sqlmodel import Session, select

from ..core.errors import api_error, fail
from ..core.hashing import sha256_hex
from ..core.time import now, zone
from .devices import GROUP_PHONE, KINDS, PERSONAL, IntegrityChecker, bind_device
from .models import Device, Enrolment, PersonRecord

CODE_DIGITS = 8
LIFETIME = timedelta(minutes=15)
MAX_TRIES = 5
OPERATOR = "operator"           # created_by for a code made with the command on the server


def code_hash(code: str) -> str:
    return sha256_hex(f"lekhasakhi:enrolment:{code}".encode())


def _open(at: datetime):
    """Codes that can still be redeemed."""
    return (Enrolment.used_at.is_(None), Enrolment.expires_at > at,  # type: ignore[union-attr]
            Enrolment.tries < MAX_TRIES)


def make_enrolment(session: Session, person_id: str, kind: str, *, group_id: str | None,
                   created_by: str) -> tuple[Enrolment, str]:
    """A new code for one person and one kind of phone. Returns the row and the code, shown once."""
    if kind not in KINDS:
        fail("device_kind_unknown", "device_kind_unknown", 422)
    if session.get(PersonRecord, person_id) is None:
        fail("unknown_person", "person_unknown", 404)
    if kind == GROUP_PHONE and group_id is None:
        fail("device_needs_group", "device_needs_group", 422)
    at = now()
    while True:                 # two open codes must never share a hash
        code = f"{secrets.randbelow(10 ** CODE_DIGITS):0{CODE_DIGITS}d}"
        hashed = code_hash(code)
        if session.exec(select(Enrolment.id).where(Enrolment.code_hash == hashed, *_open(at))).first() is None:
            break
    row = Enrolment(code_hash=hashed, person_id=person_id, kind=kind, group_id=group_id,
                    created_by=created_by, created_at=at, expires_at=at + LIFETIME)
    session.add(row)
    session.flush()
    return row, code


def count_wrong_try(session: Session) -> None:
    """A code that matched nothing: one try against every open code. The caller commits it."""
    session.execute(update(Enrolment).where(*_open(now())).values(tries=Enrolment.tries + 1))


def redeem_enrolment(session: Session, code: str, public_key: str, app_version: str, kind: str, *,
                     integrity_token: str | None = None, checker: IntegrityChecker | None = None) -> Device:
    """Bind the phone holding this code. A wrong code raises `enrolment_code_wrong`; the caller
    must then call `count_wrong_try` and commit. Any other refusal leaves the code as it was."""
    row = session.exec(select(Enrolment).where(Enrolment.code_hash == code_hash(code))
                       .order_by(Enrolment.created_at.desc()).limit(1).with_for_update()).first()  # type: ignore[attr-defined]
    if row is None:
        raise api_error("enrolment_code_wrong", "enrolment_code_wrong", 401)
    if row.used_at is not None:
        fail("enrolment_used", "enrolment_used", 409)
    if row.tries >= MAX_TRIES:
        fail("enrolment_locked", "enrolment_locked", 403)
    if row.expires_at <= now():
        fail("enrolment_expired", "enrolment_expired", 410)
    if kind != row.kind:
        fail("enrolment_kind_mismatch", "enrolment_kind_mismatch", 422)
    known = session.exec(select(Device).where(Device.public_key == public_key,
                                              Device.revoked_at.is_(None))).first()  # type: ignore[union-attr]
    if known is not None and known.kind == row.kind == PERSONAL and known.person_id == row.person_id:
        # Her own phone or browser, still bound to her, that lost its binding (a browser's storage
        # cleared or moved): the fresh code finds the same device again. Anyone else's key is refused.
        device = known
    else:
        device = bind_device(session, row.person_id, public_key, app_version, bound_by=row.created_by, kind=row.kind,
                             group_id=row.group_id, integrity_token=integrity_token, checker=checker)
    row.used_at = now()
    row.device_id = device.id
    session.add(row)
    session.flush()
    return device


def main(argv: list[str] | None = None) -> None:
    """The operator's way in on a new server: a person and a code for her own phone.

    docker compose exec app python -m app.identity.enrolment --name "Asha Devi" --group-name "Jai Maa Durga SHG"
    docker compose exec app python -m app.identity.enrolment --person <person id>

    --group-name makes that SHG in draft, with her as its CRP, so she can fill in its profile,
    add its people and make their codes. Without it she has no role and can do nothing yet.

    docker compose exec app python -m app.identity.enrolment --name "Meera" --vo-name "Ujala VO" --role president
    docker compose exec app python -m app.identity.enrolment --name "Gauri" --vo <VO id> --role secretary

    --vo-name makes a VO with her in that post; --vo gives her a post in a VO that exists.
    --link-shg <SHG id> (with either) puts that SHG under the VO: in the app neither side can see
    the other until they are linked, so the operator links them for now.
    """
    from ..core.audit import audit
    from ..core.database import SYSTEM, make_engine, scoped_session
    from ..core.settings import get_settings

    parser = argparse.ArgumentParser(prog="python -m app.identity.enrolment", description=main.__doc__)
    who = parser.add_mutually_exclusive_group(required=True)
    who.add_argument("--name", help="a new person's name")
    who.add_argument("--person", help="an existing person's id")
    place = parser.add_mutually_exclusive_group()
    place.add_argument("--group-name", help="a new SHG, in draft, with her as its CRP")
    place.add_argument("--vo-name", help="a new VO, with her in --role")
    place.add_argument("--vo", help="an existing VO's id, with her in --role")
    parser.add_argument("--role", default="president", choices=("president", "secretary", "treasurer", "bookkeeper"),
                        help="her post in the VO (default president)")
    parser.add_argument("--link-shg", action="append", default=[], help="an SHG's id to put under the VO")
    args = parser.parse_args(argv)
    settings = get_settings()
    engine = make_engine(settings.database_url)
    with scoped_session(engine, SYSTEM) as session:
        if args.name:
            from .roles import register_person
            person_id = register_person(session, args.name).id
        else:
            person_id = args.person
        group_id = None
        if args.group_name:
            from ..registry.shg_vo_clf import create_group
            from .roles import grant_role
            group_id = create_group(session, {"name": args.group_name}, created_by=OPERATOR,
                                    require_complete=False).id
            grant_role(session, person_id, group_id, "crp", granted_by=OPERATOR, resolution="first CRP, by the operator")
            audit(session, "group_created", OPERATOR, group_id, {"kind": "shg"})
        elif args.vo_name or args.vo:
            from ..models import Group
            from ..registry.shg_vo_clf import create_group, link_to_federation
            from .roles import grant_role
            if args.vo_name:
                group_id = create_group(session, {"name": args.vo_name}, kind="vo", created_by=OPERATOR,
                                        require_complete=False).id
                audit(session, "group_created", OPERATOR, group_id, {"kind": "vo"})
            else:
                found = session.get(Group, args.vo)
                if found is None or found.kind != "vo":
                    raise SystemExit(f"no VO with id {args.vo}")
                group_id = found.id
            grant_role(session, person_id, group_id, args.role, granted_by=OPERATOR, resolution="by the operator")
            for shg_id in args.link_shg:
                shg = session.get(Group, shg_id)
                if shg is None:
                    raise SystemExit(f"no SHG with id {shg_id}")
                link_to_federation(session, shg, session.get(Group, group_id), linked_by=OPERATOR)
                audit(session, "group_linked", OPERATOR, shg.id, {"parent": group_id})
        row, code = make_enrolment(session, person_id, "personal", group_id=group_id, created_by=OPERATOR)
        audit(session, "enrolment_made", OPERATOR, row.id, {"person": person_id, "kind": row.kind})
        until = row.expires_at.astimezone(zone(settings.tz))
        session.commit()
    engine.dispose()
    print(f"person {person_id}\n" + (f"group {group_id}\n" if group_id else "")
          + f"code {code} (one use, until {until:%H:%M %Z})")


if __name__ == "__main__":
    main()
