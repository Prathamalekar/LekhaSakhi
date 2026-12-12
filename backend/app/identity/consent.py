"""Her spoken consent for each use of her data, and its withdrawal.

The notice is read aloud in her language (phrases `consent_notice` and `consent_purpose_*`); she
answers, and her words must be a clear "haan" (language.intents.yes_no). Each answer is a new
row: nothing is overwritten, and the latest row for a purpose is her answer now. The row keeps
the notice version she heard, the language, her words and the time.

Withdrawing stops that use at once. What can be deleted now is (her voiceprint, for
voice_match); the rest is left to the data-rights flow in `trust`, which reads the audit row.
"""

from __future__ import annotations

from sqlmodel import Session, select

from ..core.errors import fail
from ..core.phrases import Line, say
from .models import Consent

NOTICE_VERSION = "2026-12-09.1"
GIVEN, WITHDRAWN = "given", "withdrawn"
PURPOSES = ("keep_records", "voice_transcripts", "voice_match", "whatsapp_receipts", "income_for_loans",
            "share_with_federation", "share_with_lokos", "aadhaar_check")
LANGUAGES = ("hi",)


def member_has_identity_records(session: Session, member_id: str) -> bool:
    """A PIN, a voiceprint or an Aadhaar check: then she is not a mistake to delete. (Her consent
    alone does not count: it goes with her if she was added by mistake.)"""
    from .models import IdentityCheck, MemberPin, Voiceprint

    return (session.get(MemberPin, member_id) is not None or session.get(Voiceprint, member_id) is not None
            or session.exec(select(IdentityCheck).where(IdentityCheck.member_id == member_id)).first() is not None)


def erase_identity(session: Session, member_id: str) -> dict[str, int]:
    """For trust.data_rights' erasure: her PIN and voiceprint go; any role she still holds as this
    member ends; a person who is only her (no other role still held) keeps no name or phone. Her
    consent rows stay: they prove what she agreed to, and hold no detail beyond her words."""
    from ..core.time import now
    from .models import MemberPin, PersonRecord, Role, Voiceprint

    removed = 0
    for model in (MemberPin, Voiceprint):
        row = session.get(model, member_id)
        if row is not None:
            session.delete(row)
            removed += 1
    roles = session.exec(select(Role).where(Role.member_id == member_id)).all()
    ended = 0
    for role in roles:
        if role.ended_at is None:
            role.ended_at = now()
            session.add(role)
            ended += 1
    session.flush()
    people = 0
    for person_id in {r.person_id for r in roles}:
        still = session.exec(select(Role).where(Role.person_id == person_id, Role.ended_at.is_(None))).first()  # type: ignore[union-attr]
        person = session.get(PersonRecord, person_id)
        if still is None and person is not None:
            person.name, person.phone = "Erased", None
            session.add(person)
            people += 1
    session.flush()
    return {"pin_and_voiceprint": removed, "roles_ended": ended, "people": people}


def notice_lines(purposes: tuple[str, ...] | list[str] = PURPOSES) -> list[Line]:
    """What is read to her before she answers: the notice, then one line per purpose."""
    return [say("consent_notice"), *(say(f"consent_purpose_{p}") for p in purposes)]


def _check_purposes(purposes) -> list[str]:
    clean = list(dict.fromkeys(purposes))
    if not clean or any(p not in PURPOSES for p in clean):
        fail("consent_purpose_unknown", "consent_purpose_unknown", 422)
    return clean


def latest(session: Session, member_id: str) -> dict[str, Consent]:
    """Her answer now, per purpose (only purposes she has answered)."""
    rows = session.exec(select(Consent).where(Consent.member_id == member_id)
                        .order_by(Consent.created_at, Consent.id)).all()
    return {r.purpose: r for r in rows}


def has_consent(session: Session, member_id: str, purpose: str) -> bool:
    row = latest(session, member_id).get(purpose)
    return row is not None and row.action == GIVEN


def require_consent(session: Session, member_id: str, purpose: str) -> None:
    if not has_consent(session, member_id, purpose):
        fail("consent_missing", "consent_missing", 403)


def check_answer(purposes: list[str], said: str, *, notice_version: str = NOTICE_VERSION,
                 language: str = "hi") -> tuple[list[str], str]:
    """Her answer, checked before anything about her is saved: known purposes, today's notice,
    a known language and a clear "haan". Returns (purposes, her words)."""
    from ..voice.parse.intents import YES, yes_no

    clean = _check_purposes(purposes)
    if notice_version != NOTICE_VERSION:
        fail("consent_notice_old", "consent_notice_old", 409)
    if language not in LANGUAGES:
        fail("consent_language", "consent_language", 422)
    words = " ".join(said.split())[:200]
    if yes_no(words) != YES:
        fail("consent_not_yes", "consent_not_yes", 422)
    return clean, words


def record_consent(session: Session, member, purposes: list[str], said: str, *, recorded_by: str,
                   notice_version: str = NOTICE_VERSION, language: str = "hi") -> list[Consent]:
    """Save her "haan" to the notice for these purposes. Refuses an old notice or an unclear answer."""
    clean, words = check_answer(purposes, said, notice_version=notice_version, language=language)
    rows = [Consent(group_id=member.group_id, member_id=member.id, purpose=p, action=GIVEN,
                    notice_version=notice_version, language=language, said=words, recorded_by=recorded_by)
            for p in clean]
    session.add_all(rows)
    session.flush()
    return rows


def withdraw_consent(session: Session, member, purpose: str, *, recorded_by: str, said: str = "") -> Consent:
    """Stop one use of her data from now on."""
    from .models import Voiceprint

    _check_purposes([purpose])
    if not has_consent(session, member.id, purpose):
        fail("consent_not_given", "consent_not_given", 409)
    row = Consent(group_id=member.group_id, member_id=member.id, purpose=purpose, action=WITHDRAWN,
                  notice_version=NOTICE_VERSION, language="hi", said=" ".join(said.split())[:200],
                  recorded_by=recorded_by)
    session.add(row)
    if purpose == "voice_match":
        voiceprint = session.get(Voiceprint, member.id)
        if voiceprint is not None:
            session.delete(voiceprint)
    session.flush()
    return row
