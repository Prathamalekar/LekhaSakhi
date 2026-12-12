"""The trust module over HTTP: odd-pattern flags, disputes, data-rights requests and the published
daily fingerprints. "Hisaab jaanchiye" itself stays at GET /books/check (routes.books)."""

from __future__ import annotations

import json
from datetime import date, timedelta
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlmodel import Session

from ..core.audit import audit
from ..core.settings import Settings
from ..identity import Person, current_person
from ..trust import anchor
from ..trust.anomaly import clear_flag, flag_line, flags_of, scan_anomalies
from ..trust.data_rights import data_request, requests_of
from ..trust.disputes import disputes_of, escalate_dispute, open_dispute, resolve_dispute
from ..trust.models import DataRequest, TrustFlag
from ..trust.schemas import (DataRequestAnswerOut, DataRequestOut, DayRootOut, DisputeAnswerOut, DisputeOut,
                             FlagOut)
from .common import get_session, get_settings, phrase, the_group, the_member, today
from .proposals import proposal_out

router = APIRouter()
SCAN_DAYS = 90


class ScanIn(BaseModel):
    start: date | None = None
    end: date | None = None


class NoteIn(BaseModel):
    note: str


class DisputeIn(BaseModel):
    said: str
    entry_id: str | None = None


class ResolveIn(BaseModel):
    decision: str           # correct | explain
    said: str               # the group's words, read aloud


class DataRequestIn(BaseModel):
    kind: str               # access | correction | nominee | erasure
    said: str               # her words: for a change, her "haan" to its read-back
    changes: dict[str, Any] | None = None


def _flag(session: Session, f: TrustFlag) -> FlagOut:  # type: ignore[valid-type]
    return FlagOut(**f.model_dump(exclude={"detail"}), detail=json.loads(f.detail),
                   line=phrase(flag_line(session, f)))


def _request(row: DataRequest) -> DataRequestOut:  # type: ignore[valid-type]
    return DataRequestOut(**row.model_dump(exclude={"detail"}), detail=json.loads(row.detail))


@router.get("/trust/flags", response_model=list[FlagOut])
def list_flags(status: str = "open", session: Session = Depends(get_session)) -> list:
    """Odd patterns found by the scans, for a person to look at: open, cleared or all."""
    group = the_group(session)
    return [_flag(session, f) for f in flags_of(session, group.id, None if status == "all" else status)]


@router.post("/trust/scan", response_model=list[FlagOut])
def scan_now(body: ScanIn, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)) -> list:
    """`scan_anomalies` now, for a period (the last 90 days by default). The worker runs it hourly."""
    group = the_group(session)
    end = body.end or today(settings)
    found = scan_anomalies(session, group.id, body.start or end - timedelta(days=SCAN_DAYS), end)
    out = [_flag(session, f) for f in found]
    session.commit()
    return out


@router.post("/trust/flags/{flag_id}/clear", response_model=FlagOut)
def clear_a_flag(flag_id: str, body: NoteIn, session: Session = Depends(get_session),
          person: Person = Depends(current_person)) -> FlagOut:  # type: ignore[valid-type]
    """Someone looked: the flag stays, marked cleared with what they found."""
    f = clear_flag(session, flag_id, body.note, cleared_by=person.id)
    audit(session, "flag_cleared", person.id, f.id, {"rule": f.rule})
    out = _flag(session, f)
    session.commit()
    return out


@router.get("/trust/fingerprints", response_model=list[DayRootOut])
def list_fingerprints(limit: int = 30, session: Session = Depends(get_session)) -> list:
    """Each day's root over every group's seals, and whether it reached the public log. Hashes only:
    a VO (or anyone signed in) keeps these to check a seal's proof later."""
    return [DayRootOut(**vars(d)) for d in anchor.recent_roots(session, limit)]


@router.post("/members/{member_id}/disputes", response_model=DisputeAnswerOut)
def open_her_dispute(member_id: str, body: DisputeIn, session: Session = Depends(get_session),
            person: Person = Depends(current_person)) -> DisputeAnswerOut:
    """`open_dispute`: she disagrees with her record; her words are kept as said."""
    d, line = open_dispute(session, the_member(session, member_id), body.said, opened_by=person.id,
                           entry_id=body.entry_id)
    audit(session, "dispute_opened", person.id, d.id, {"member_id": member_id, "entry_id": body.entry_id})
    out = DisputeAnswerOut(dispute=DisputeOut(**d.model_dump()), line=phrase(line))
    session.commit()
    return out


@router.get("/disputes", response_model=list[DisputeOut])
def list_disputes(member_id: str | None = None, open_only: bool = False, session: Session = Depends(get_session)) -> list:
    """The group's disputes, or one member's (she may read her own)."""
    group = the_group(session)
    out = [DisputeOut(**d.model_dump()) for d in disputes_of(session, group.id, member_id, open_only)]
    session.commit()        # a correction carried out since moved its dispute on
    return out


@router.post("/disputes/{dispute_id}/resolve", response_model=DisputeAnswerOut)
def resolve_a_dispute(dispute_id: str, body: ResolveIn, session: Session = Depends(get_session),
            person: Person = Depends(current_person)) -> DisputeAnswerOut:
    """`resolve_dispute`: the group's decision in an open meeting, read aloud."""
    d, line, proposal = resolve_dispute(session, dispute_id, body.decision, body.said, resolved_by=person.id)
    audit(session, "dispute_resolved", person.id, d.id, {"decision": d.decision, "proposal_id": d.proposal_id})
    out = DisputeAnswerOut(dispute=DisputeOut(**d.model_dump()), line=phrase(line),
                           proposal=proposal_out(session, proposal) if proposal else None)
    session.commit()
    return out


class EscalateIn(BaseModel):
    said: str               # why she sends it to her VO, in her words


@router.post("/disputes/{dispute_id}/escalate", response_model=DisputeAnswerOut)
def escalate_a_dispute(dispute_id: str, body: EscalateIn, session: Session = Depends(get_session),
                       person: Person = Depends(current_person)) -> DisputeAnswerOut:
    """She sends her own dispute to her VO, with why; her words go with it, so only she may."""
    d, line = escalate_dispute(session, dispute_id, body.said, by=person.id)
    audit(session, "dispute_escalated", person.id, d.id, {"vo_id": d.escalated_to})
    out = DisputeAnswerOut(dispute=DisputeOut(**d.model_dump()), line=phrase(line))
    session.commit()
    return out


@router.post("/members/{member_id}/data-requests", response_model=DataRequestAnswerOut)
def make_data_request(member_id: str, body: DataRequestIn, session: Session = Depends(get_session),
                           settings: Settings = Depends(get_settings),
                           person: Person = Depends(current_person)) -> DataRequestAnswerOut:
    """`data_request`: access, correction, nominee or erasure, with her words."""
    result = data_request(session, the_member(session, member_id), body.kind, body.said, requested_by=person.id,
                          changes=body.changes, settings=settings)
    audit(session, "data_request", person.id, result.request.id, {"member_id": member_id, "kind": body.kind,
                                                                  "status": result.request.status})
    out = DataRequestAnswerOut(request=_request(result.request), line=phrase(result.line), data=result.data,
                               proposal=proposal_out(session, result.proposal) if result.proposal else None)
    session.commit()
    return out


@router.get("/members/{member_id}/data-requests", response_model=list[DataRequestOut])
def list_data_requests(member_id: str, session: Session = Depends(get_session)) -> list:
    return [_request(r) for r in requests_of(session, the_member(session, member_id).id)]
