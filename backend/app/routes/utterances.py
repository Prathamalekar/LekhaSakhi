"""Everything said in the meeting, as text (audio is never stored)."""

import json

from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from ..core.ids import new_id
from ..models import Utterance
from ..schemas import UtteranceIn, UtteranceOut
from .common import get_session, require_open, the_meeting, the_member

router = APIRouter()


def add_utterance(session: Session, meeting_id: str, kind: str, text: str, member_id: str | None = None,
                  alternatives: list | None = None, confidence: float | None = None, source: str = "browser",
                  id: str | None = None) -> Utterance:
    """Store one transcript with the next u-number for this meeting. The caller commits."""
    last = session.exec(select(Utterance).where(Utterance.meeting_id == meeting_id)
                        .order_by(Utterance.seq.desc())).first()
    row = Utterance(id=id or new_id(), meeting_id=meeting_id, seq=(last.seq + 1) if last else 1, kind=kind,
                    member_id=member_id, text=" ".join(text.split()),
                    alternatives=json.dumps(alternatives or [], ensure_ascii=False), confidence=confidence,
                    source=source)
    session.add(row)
    session.flush()
    return row


def utterance_out(u: Utterance) -> UtteranceOut:
    return UtteranceOut(id=f"u{u.seq}", seq=u.seq, kind=u.kind, member_id=u.member_id, text=u.text,
                        confidence=u.confidence, spoken_at=u.spoken_at.isoformat(), source=u.source)


@router.post("/meetings/{meeting_id}/utterances", response_model=UtteranceOut)
def record(meeting_id: str, body: UtteranceIn, session: Session = Depends(get_session)) -> UtteranceOut:
    meeting = the_meeting(session, meeting_id)
    if body.kind != "closing_question":   # the closing question comes right after the cash check closes it
        require_open(meeting)
    if body.member_id is not None:
        the_member(session, body.member_id)
    row = add_utterance(session, meeting_id, body.kind, body.text, body.member_id,
                        [a.model_dump() for a in body.alternatives], body.confidence, body.source)
    session.commit()
    return utterance_out(row)


@router.get("/meetings/{meeting_id}/utterances", response_model=list[UtteranceOut])
def transcript(meeting_id: str, session: Session = Depends(get_session)) -> list[UtteranceOut]:
    the_meeting(session, meeting_id)
    rows = session.exec(select(Utterance).where(Utterance.meeting_id == meeting_id).order_by(Utterance.seq)).all()
    return [utterance_out(u) for u in rows]
