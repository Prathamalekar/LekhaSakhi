""""Hisaab jaanchiye": anyone can ask the app to prove the books are as they were written.

`check_books` walks the whole hash chain (ledger.verify_chain), then every seal: its payload
still hashes to what was signed, it follows the previous seal, the chain still holds the entry
it names, and enough office bearers' signatures over it still verify against their public
keys. Every entry that came from a proposal must have been approved the same way.
The first problem found is said in plain words.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from sqlmodel import Session, select

from ..approvals.models import APPROVE, EXECUTED, Proposal, Signature
from ..approvals.proposals import document_hash, payload_of as proposal_payload
from ..core.hashing import canonical_json, sha256_hex
from ..core.phrases import Line, say
from ..identity.models import Passkey
from ..identity.passkeys import recheck_offline_signature, recheck_signature
from ..ledger.chain import GENESIS, verify_chain
from ..ledger.models import JournalEntry, Seal


@dataclass(frozen=True)
class BooksCheck:
    ok: bool
    entries: int
    seals: int
    problem: str | None = None      # entry_missing | entry_out_of_order | entry_changed | entry_unbalanced
    seq: int | None = None          # | seal_changed | seal_order | seal_signatures | approval_missing
    line: Line | None = None


def _count(n: int) -> Line:
    from ..voice.readback import to_hindi_words
    return Line(to_hindi_words(n), str(n))


def approvals_hold(session: Session, proposal: Proposal | None, rp_id: str) -> bool:
    """The proposal is unchanged and at least its required number of signatures verify."""
    if proposal is None or document_hash(proposal) != proposal.payload_hash:
        return False
    good = 0
    for sig in session.exec(select(Signature).where(Signature.proposal_id == proposal.id,
                                                    Signature.decision == APPROVE)).all():
        key = session.get(Passkey, sig.passkey_id)
        if key and key.person_id == sig.person_id and _signature_holds(session, sig, proposal, key, rp_id):
            good += 1
    return good >= proposal.required_count


def _signature_holds(session: Session, sig: Signature, proposal: Proposal, key: Passkey, rp_id: str) -> bool:
    """Online: the challenge ends with the proposal's hash. Offline (S3): the challenge is made from
    the request event's hash, nonce and time, and that event, kept by sync, made this proposal."""
    if sig.subject_event_id is None:
        return recheck_signature(key.public_key, challenge=sig.challenge, payload_hash=proposal.payload_hash,
                                 authenticator_data=sig.authenticator_data, client_data_json=sig.client_data_json,
                                 signature=sig.signature, rp_id=rp_id)
    from ..sync.events import event_proposal

    if event_proposal(session, sig.subject_event_id) != (sig.subject_hash, proposal.id):
        return False
    return recheck_offline_signature(key.public_key, subject_hash=sig.subject_hash or "", nonce=sig.nonce or "",
                                     issued_at=sig.issued_at or "", authenticator_data=sig.authenticator_data,
                                     client_data_json=sig.client_data_json, signature=sig.signature, rp_id=rp_id)


def check_books(session: Session, group_id: str, rp_id: str) -> BooksCheck:
    chain = verify_chain(session, group_id)
    seals = list(session.exec(select(Seal).where(Seal.group_id == group_id).order_by(Seal.seq)).all())
    if not chain.ok:
        return BooksCheck(False, chain.entries, len(seals), f"entry_{chain.problem}", chain.broken_seq,
                          say("books_broken_entry", seq=_count(chain.broken_seq or 0)))
    hashes = {e.seq: e.hash for e in session.exec(select(JournalEntry).where(JournalEntry.group_id == group_id)).all()}

    previous = GENESIS
    for expected, seal in enumerate(seals, start=1):
        payload = json.loads(seal.payload)
        number = _count(payload.get("number", seal.seq))
        if seal.seq != expected or seal.prev_seal_hash != previous or payload.get("prev_seal_hash") != previous:
            return BooksCheck(False, chain.entries, len(seals), "seal_order", seal.seq,
                              say("books_broken_seal", number=number))
        if sha256_hex(canonical_json(payload)) != seal.payload_hash or \
                hashes.get(payload.get("last_entry_seq"), GENESIS) != payload.get("last_entry_hash"):
            return BooksCheck(False, chain.entries, len(seals), "seal_changed", seal.seq,
                              say("books_broken_seal", number=number))
        proposal = session.get(Proposal, seal.proposal_id)
        if proposal is None or proposal.kind != "meeting_seal" or proposal_payload(proposal) != payload or \
                not approvals_hold(session, proposal, rp_id):
            return BooksCheck(False, chain.entries, len(seals), "seal_signatures", seal.seq,
                              say("books_broken_seal", number=number))
        previous = seal.payload_hash

    for entry in session.exec(select(JournalEntry).where(JournalEntry.group_id == group_id,
                                                         JournalEntry.proposal_id.is_not(None))  # type: ignore[union-attr]
                              .order_by(JournalEntry.seq)).all():
        proposal = session.get(Proposal, entry.proposal_id)
        if proposal is None or proposal.status != EXECUTED or not approvals_hold(session, proposal, rp_id):
            return BooksCheck(False, chain.entries, len(seals), "approval_missing", entry.seq,
                              say("books_broken_approval", seq=_count(entry.seq)))

    return BooksCheck(True, chain.entries, len(seals), line=say("books_ok", entries=_count(chain.entries),
                                                                seals=_count(len(seals))))
