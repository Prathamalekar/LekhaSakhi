"""Aadhaar face or fingerprint check through a licensed partner (a later stage switches it on).

The phone gets a one-time token from the partner's own SDK; we send only that token and keep
the answer: verified or not, and the partner's reference. The Aadhaar number never reaches us:
a 12-digit token or reference is refused. It needs her aadhaar_check consent and a configured
partner (app.state.aadhaar_partner; none means "Aadhaar check not set").
"""

from __future__ import annotations

import re
from typing import Protocol

from sqlmodel import Session, select

from ..core.errors import api_error, fail
from .consent import require_consent
from .models import IdentityCheck

METHODS = ("face", "fingerprint")
_AADHAAR_LIKE = re.compile(r"^\d{12}$")


class AadhaarPartner(Protocol):
    name: str

    def verify(self, token: str, method: str) -> tuple[bool, str]: ...


def _looks_like_aadhaar(text: str) -> bool:
    return bool(_AADHAAR_LIKE.match(re.sub(r"[\s-]", "", text)))


def aadhaar_check(session: Session, member, token: str, method: str, partner: AadhaarPartner | None, *,
                  checked_by: str) -> IdentityCheck:
    """Ask the partner whether she is who her Aadhaar says. Keeps only the result and reference."""
    require_consent(session, member.id, "aadhaar_check")
    if partner is None:
        raise api_error("aadhaar_partner_not_set", "aadhaar_partner_not_set", 503)
    if method not in METHODS:
        fail("aadhaar_method", "aadhaar_method", 422)
    token = token.strip()
    if not token or _looks_like_aadhaar(token):
        fail("aadhaar_number_refused", "aadhaar_number_refused", 422)
    verified, reference = partner.verify(token, method)
    reference = str(reference).strip()[:100]
    if _looks_like_aadhaar(reference):
        fail("aadhaar_partner_bad", "aadhaar_partner_bad", 502)
    row = IdentityCheck(group_id=member.group_id, member_id=member.id, kind="aadhaar", method=method,
                        verified=bool(verified), reference=reference, partner=partner.name[:40],
                        checked_by=checked_by)
    session.add(row)
    session.flush()
    return row


def aadhaar_status(session: Session, member_id: str) -> IdentityCheck | None:
    """Her latest Aadhaar check, if any: the only Aadhaar fact the app keeps."""
    return session.exec(select(IdentityCheck).where(IdentityCheck.member_id == member_id,
                                                    IdentityCheck.kind == "aadhaar")
                        .order_by(IdentityCheck.checked_at.desc())).first()  # type: ignore[attr-defined]
