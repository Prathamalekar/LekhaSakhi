"""Loads and resets the demo group from backend/seed/jai_maa_durga_shg.json."""

from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from .core.database import SYSTEM, scoped_session
from .ledger.opening import open_member, set_earnings_brought_forward
from .core.hashing import canonical_json
from .models import Group, Member
from .registry.models import GroupVersion
from .registry.shg_vo_clf import profile_of

# backend/seed locally; /app/seed in the Docker image (the Dockerfile copies it there).
# Every table the demo reset empties. audit_log is not one of them: the audit survives a reset,
# and neither is location: the LGD list is reference data, not the demo's.
APP_TABLES = ("group", "member", "meeting", "attendance", "transaction", "event", "utterance",
              "meeting_notes", "person", "role", "passkey", "challenge", "account", "journal_entry", "posting",
              "proposal", "signature", "seal", "device", "device_session", "consent", "member_pin",
              "voiceprint", "identity_check", "recovery", "group_version", "bylaws", "name_variant",
              "bank_account", "cutoff_sheet", "turn", "group_transaction", "practice_meeting", "ledger_period",
              "daily_fingerprint", "loan_request", "loan", "loan_schedule", "loan_instalment", "group_loan",
              "group_loan_payment", "bank_transaction", "bank_statement_line", "bank_task", "upi_request",
              "idempotent_request", "device_event", "change", "offline_nonce", "enrolment", "trust_flag", "dispute",
              "data_request", "fingerprint_publication", "incident", "job_run", "notify_message", "notify_preference",
              "planner_goal", "planner_enrolment", "livelihood_plan", "livelihood_entry", "livelihood_activity",
              "federation_link_code", "federation_cif_payment", "federation_cif", "member_change", "profile_conflict")
SEED_FILE = Path(__file__).resolve().parent.parent / "seed" / "jai_maa_durga_shg.json"


def load_seed_data(path: Path = SEED_FILE) -> dict:
    with path.open(encoding="utf-8") as f:
        return json.load(f)


SEEDED_BY = "seed"


def _insert(session: Session, data: dict) -> None:
    """The demo group: its profile, founding bylaws, members with their name variants and their
    (demo) spoken consent, and opening balances."""
    from datetime import date

    from .identity.consent import NOTICE_VERSION
    from .identity.models import Consent
    from .registry.bylaws import set_bylaws
    from .registry.models import NameVariant

    g = data["group"]
    group = Group(name=g["name"], kind="shg")
    session.add(group)
    session.flush()
    session.add(GroupVersion(group_id=group.id, version=1, profile=canonical_json(profile_of(group)).decode("utf-8"),
                             reason="demo", changed_by=SEEDED_BY))
    set_bylaws(session, group.id, {"compulsory_savings": g["savings_per_meeting"],
                                   "loan_interest_percent_per_month": g["interest_rate_percent_per_month"],
                                   "meeting_frequency": g["meeting_frequency"]},
               effective_from=date(2000, 1, 1), resolution="Demo group rules", set_by=SEEDED_BY)
    set_earnings_brought_forward(session, group.id, g.get("opening_earnings", 0), created_by=SEEDED_BY)
    for m in data["members"]:
        member = Member(group_id=group.id, name_roman=m["name_roman"], name_devanagari=m["name_devanagari"])
        session.add(member)
        session.flush()
        session.add(Consent(group_id=group.id, member_id=member.id, purpose="keep_records", action="given",
                            notice_version=NOTICE_VERSION, language="hi", said="haan (demo)", recorded_by=SEEDED_BY))
        seen: set[str] = set()
        for text_ in [m["name_roman"].lower(), *m.get("aliases", [])]:
            if text_.lower() not in seen:
                seen.add(text_.lower())
                session.add(NameVariant(group_id=group.id, member_id=member.id, text=text_, added_by=SEEDED_BY))
        session.flush()
        open_member(session, group.id, member.id, savings=m["savings_total"], loan=m["loan_principal"],
                    created_by=SEEDED_BY)


def seed_if_empty(engine: Engine, path: Path = SEED_FILE) -> bool:
    """Load the demo group on first start. Returns True if it loaded anything."""
    with scoped_session(engine, SYSTEM) as session:
        if session.exec(select(Group)).first() is not None:
            return False
        _insert(session, load_seed_data(path))
        session.commit()
    return True


def reset_demo(engine: Engine, path: Path = SEED_FILE, with_demo: bool = True) -> None:
    """Empty every table (history included); reload the demo group, or leave the app empty.

    TRUNCATE skips the append-only triggers, as dropping the tables did before; it is the demo
    reset's alone, and becomes practice mode (never in production) in a later stage.
    """
    with scoped_session(engine, SYSTEM) as session:
        tables = ", ".join(f'"{t}"' for t in APP_TABLES)           # constant table names, never user input
        session.execute(text(f"TRUNCATE {tables}"))  # nosemgrep: python.sqlalchemy.security.audit.avoid-sqlalchemy-text.avoid-sqlalchemy-text
        if with_demo:
            _insert(session, load_seed_data(path))
        session.commit()
