"""The books over HTTP: the journal, corrections, and "Hisaab jaanchiye" (app.ledger, app.trust)."""

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlmodel import Session, select

from ..approvals.schemas import ProposalOut
from ..core.audit import audit
from ..core.settings import Settings
from ..identity import Person, current_person
from ..ledger.models import JournalEntry, Posting
from ..meetings.lifecycle import propose_correction
from ..schemas import BooksCheckOut, CorrectionIn, EntryRowOut
from ..trust.verify import check_books
from .common import get_session, get_settings, phrase, the_group
from .proposals import proposal_out

router = APIRouter()


@router.get("/ledger/entries", response_model=list[EntryRowOut])
def entries(limit: int = 50, session: Session = Depends(get_session)) -> list[EntryRowOut]:
    """The latest journal entries, newest first, each with its total and what reversed it."""
    group = the_group(session)
    rows = session.exec(select(JournalEntry).where(JournalEntry.group_id == group.id)
                        .order_by(JournalEntry.seq.desc()).limit(max(1, min(limit, 200)))).all()  # type: ignore[attr-defined]
    ids = [e.id for e in rows]
    totals = dict(session.exec(select(Posting.entry_id, func.sum(Posting.debit))
                               .where(Posting.entry_id.in_(ids)).group_by(Posting.entry_id)).all()) if ids else {}  # type: ignore[attr-defined]
    reversed_by = dict(session.exec(select(JournalEntry.reverses_id, JournalEntry.id)
                                    .where(JournalEntry.reverses_id.in_(ids))).all()) if ids else {}  # type: ignore[union-attr]
    return [EntryRowOut(id=e.id, seq=e.seq, kind=e.kind, narration=e.narration, meeting_id=e.meeting_id,
                        member_id=e.member_id, amount=int(totals.get(e.id, 0)), created_at=e.created_at,
                        reversed_by=reversed_by.get(e.id)) for e in rows]


@router.post("/corrections", response_model=ProposalOut)
def correction(body: CorrectionIn, session: Session = Depends(get_session),
               person: Person = Depends(current_person)) -> ProposalOut:
    """A mistake in the books is fixed by reversing its entry, once two office bearers sign."""
    group = the_group(session)
    p = propose_correction(session, group.id, body.entry_id, body.reason, requested_by=person.id)
    out = proposal_out(session, p)
    session.commit()
    return out


@router.get("/books/check", response_model=BooksCheckOut)
def books_check(session: Session = Depends(get_session), settings: Settings = Depends(get_settings),
                person: Person = Depends(current_person)) -> BooksCheckOut:
    """"Hisaab jaanchiye": re-check every entry, seal and signature, and say the result."""
    group = the_group(session)
    result = check_books(session, group.id, settings.webauthn_rp_id)
    if not result.ok:
        audit(session, "books_check_failed", person.id, group.id, {"problem": result.problem, "seq": result.seq})
        session.commit()
    return BooksCheckOut(ok=result.ok, entries=result.entries, seals=result.seals, problem=result.problem,
                         seq=result.seq, line=phrase(result.line))
