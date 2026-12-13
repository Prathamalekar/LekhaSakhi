"""Proposals and office bearers' fingerprint signatures (app.approvals)."""

import json
from typing import Any

from fastapi import APIRouter, Depends
from sqlmodel import Session

from ..approvals.models import APPROVE, Proposal
from ..approvals.pause import pause_money, resume_money
from ..approvals.proposals import (add_signature, begin_proposal_signature, cancel, describe, execute, explain,
                                   get_proposal, give_consent, involving, is_paused, open_proposals, payload_of,
                                   proposal_status, signatures_of, status_line, who_can_sign)
from ..approvals.schemas import (ConsentIn, InvolvedOut, PauseIn, ProposalOut, SignatureIn, SignatureOptionsIn,
                                 SignedOut, SignerOut, StatusOut)
from ..core.audit import audit
from ..core.settings import Settings
from ..identity import Person, current_person
from ..identity.models import PersonRecord
from ..models import Member
from ..identity.roles import OFFICE_BEARER_ROLES, office_bearers_locked, require
from ..identity.schemas import OfficeBearersIn
from ..schemas import MoneyStatusOut, PhraseOut
from .common import get_session, get_settings, phrase, the_group

router = APIRouter()


def _devanagari(session: Session, member_id: str | None) -> str | None:
    member = session.get(Member, member_id) if member_id else None
    return member.name_devanagari if member else None


def proposal_out(session: Session, p: Proposal) -> ProposalOut:
    signed = signatures_of(session, p)
    names = {s.person_id: (session.get(PersonRecord, s.person_id) or PersonRecord(name="?")).name for s in signed}
    return ProposalOut(
        id=p.id, kind=p.kind, status=p.status, meeting_id=p.meeting_id, for_member_id=p.for_member_id,
        payload=payload_of(p), payload_hash=p.payload_hash, required_count=p.required_count,
        approvals=sum(s.decision == APPROVE for s in signed),
        signed=[SignedOut(person_id=s.person_id, name=names[s.person_id], role=s.role, decision=s.decision,
                          reason=s.reason, signed_at=s.signed_at) for s in signed],
        signers=[SignerOut(person_id=ob.person_id, name=ob.name, name_devanagari=_devanagari(session, ob.member_id),
                           role=ob.role, member_id=ob.member_id,
                           can_sign=why is None, why_not=why) for ob, why in who_can_sign(session, p)],
        read_back=phrase(describe(session, p)), status_line=phrase(status_line(session, p)), reason=p.reason,
        result=json.loads(p.result or "{}"), expires_at=p.expires_at, rules_version=p.rules_version,
        bylaws_version=p.bylaws_version, needs_consent=p.needs_consent, consented=bool(p.consent))


@router.get("/proposals", response_model=list[ProposalOut])
def list_open(meeting_id: str | None = None, session: Session = Depends(get_session)) -> list[ProposalOut]:
    """Proposals still waiting (or approved and not yet done), oldest first."""
    group = the_group(session)
    out = [proposal_out(session, p) for p in open_proposals(session, group.id, meeting_id)]
    session.commit()                    # expired ones were marked
    return out


@router.get("/proposals/mine", response_model=list[InvolvedOut], response_model_by_alias=True)
def mine(person: Person = Depends(current_person), session: Session = Depends(get_session)) -> list[InvolvedOut]:
    """The open proposals this person is part of, each with the line her phone says: in her SHG, and
    in a VO or CLF where she holds a post (a CIF loan she signs)."""
    groups = [the_group(session).id] if person.all_groups else sorted(person.group_ids)
    out = [InvolvedOut(proposal=proposal_out(session, p), as_=how)
           for group_id in groups for p, how in involving(session, group_id, person.id)]
    session.commit()
    return out


@router.get("/proposals/{proposal_id}", response_model=ProposalOut)
def one(proposal_id: str, session: Session = Depends(get_session)) -> ProposalOut:
    out = proposal_out(session, get_proposal(session, proposal_id))
    session.commit()
    return out


@router.get("/proposals/{proposal_id}/why", response_model=PhraseOut)
def why(proposal_id: str, session: Session = Depends(get_session)) -> PhraseOut:
    """"Kyun?": why this proposal needs the signatures it needs."""
    return phrase(explain(session, get_proposal(session, proposal_id)))


@router.get("/proposals/{proposal_id}/status", response_model=StatusOut)
def status(proposal_id: str, session: Session = Depends(get_session)) -> StatusOut:
    """`proposal_status`: where it stands, and the line every phone involved says."""
    s = proposal_status(session, get_proposal(session, proposal_id))
    session.commit()
    return StatusOut(id=s.id, kind=s.kind, status=s.status, approvals=s.approvals, left=s.left,
                     needs_consent=s.needs_consent, consented=s.consented, line=phrase(s.line), expires_at=s.expires_at)


@router.post("/proposals/{proposal_id}/consent", response_model=ProposalOut)
def consent(proposal_id: str, body: ConsentIn, session: Session = Depends(get_session)) -> ProposalOut:
    """The member it is for answers its read-back herself: "haan" sends it on, "nahi" cancels it."""
    p = give_consent(session, get_proposal(session, proposal_id), body.said)
    out = proposal_out(session, p)
    session.commit()
    return out


@router.post("/proposals/{proposal_id}/signatures/options")
def signature_options(proposal_id: str, body: SignatureOptionsIn, session: Session = Depends(get_session),
                      settings: Settings = Depends(get_settings)) -> dict[str, Any]:
    """Her fingerprint request, bound to this proposal's hash."""
    options = begin_proposal_signature(session, proposal_id, body.person_id, settings)
    session.commit()
    return options


@router.post("/proposals/{proposal_id}/signatures", response_model=ProposalOut)
def sign(proposal_id: str, body: SignatureIn, session: Session = Depends(get_session),
         settings: Settings = Depends(get_settings), person: Person = Depends(current_person)) -> ProposalOut:
    """One office bearer's signed yes or no. The last needed yes runs the proposal, once."""
    p = add_signature(session, proposal_id, body.credential, settings, decision=body.decision, reason=body.reason)
    audit(session, "proposal_signed", person.id, p.id, {"kind": p.kind, "decision": body.decision, "status": p.status})
    out = proposal_out(session, p)
    session.commit()
    return out


@router.post("/proposals/{proposal_id}/execute", response_model=ProposalOut)
def retry(proposal_id: str, session: Session = Depends(get_session)) -> ProposalOut:
    """Run an approved proposal that waited (for example while the group's money was paused)."""
    p = execute(session, get_proposal(session, proposal_id))
    out = proposal_out(session, p)
    session.commit()
    return out


@router.post("/proposals/{proposal_id}/cancel", response_model=ProposalOut)
def withdraw(proposal_id: str, session: Session = Depends(get_session)) -> ProposalOut:
    p = cancel(session, get_proposal(session, proposal_id), "withdrawn")
    out = proposal_out(session, p)
    session.commit()
    return out


@router.get("/money", response_model=MoneyStatusOut)
def money_status(session: Session = Depends(get_session)) -> dict:
    return {"paused": is_paused(session, the_group(session).id)}


@router.post("/money/pause", response_model=ProposalOut)
def pause(body: PauseIn, session: Session = Depends(get_session),
          person: Person = Depends(current_person)) -> ProposalOut:
    """The emergency stop. One office bearer's fingerprint pauses all money proposals."""
    group = the_group(session)
    p = pause_money(session, group.id, requested_by=person.id, reason=body.reason)
    out = proposal_out(session, p)
    session.commit()
    return out


@router.post("/money/resume", response_model=ProposalOut)
def resume(session: Session = Depends(get_session), person: Person = Depends(current_person)) -> ProposalOut:
    group = the_group(session)
    p = resume_money(session, group.id, requested_by=person.id)
    out = proposal_out(session, p)
    session.commit()
    return out


@router.post("/office-bearers/proposals", response_model=ProposalOut)
def propose_office_bearers(body: OfficeBearersIn, session: Session = Depends(get_session),
                           person: Person = Depends(current_person)) -> ProposalOut:
    """A change of office bearers once they have passkeys: two of them must approve it."""
    group = the_group(session)
    require(session, person, "manage_people", group.id)
    if not office_bearers_locked(session, group.id):
        from ..core.errors import fail
        fail("not_locked", "office_bearers_not_locked", 409)
    from ..registry.office_bearers import set_office_bearers

    p = set_office_bearers(session, group.id, {r: getattr(body, r) for r in OFFICE_BEARER_ROLES},
                           resolution=body.resolution, requested_by=person.id)
    out = proposal_out(session, p)
    session.commit()
    return out
