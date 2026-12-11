"""`audit_pack`: everything an auditor reads, for a period, read-only: the books check, the trial
balance, the year's statements, every account's movements, the seals with their hashes, and the
correction log (corrections, reversals, write-offs and reschedules with how they were decided)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from sqlmodel import Session, select

from ..approvals.models import Proposal, Signature
from ..approvals.proposals import describe
from ..core.time import INDIA_TZ, now, zone
from ..ledger.books import AccountLedger, general_ledger
from ..ledger.dates import after, day_start
from ..ledger.models import Seal
from ..ledger.positions import TrialBalance, trial_balance
from ..ledger.seals import chain_head
from ..meetings.models import Meeting
from ..trust.verify import BooksCheck, check_books
from .annual import AnnualAccounts, annual_accounts, annual_html
from .layout import day, esc, money, page, section, table

CORRECTIONS = ("correction", "loan_write_off", "loan_reschedule", "settlement", "share_out", "data_erasure")


@dataclass(frozen=True)
class SealRow:
    seq: int
    meeting: str
    on: date
    payload_hash: str
    prev_hash: str


@dataclass(frozen=True)
class CorrectionRow:
    on: date
    kind: str
    status: str
    what: str
    approve: int
    reject: int


@dataclass(frozen=True)
class AuditPack:
    group: str
    start: date
    end: date
    check: BooksCheck
    trial: TrialBalance
    accounts: AnnualAccounts
    ledgers: list[AccountLedger]
    seals: list[SealRow]
    corrections: list[CorrectionRow]
    chain: tuple[int, str]
    tz: str = INDIA_TZ


def audit_pack(session: Session, group_id: str, start: date, end: date, *, group_name: str, rp_id: str,
               tz: str = INDIA_TZ) -> AuditPack:
    since, until = day_start(start, tz), after(end, tz)
    seals = session.exec(select(Seal, Meeting).join(Meeting, Meeting.id == Seal.meeting_id)
                         .where(Seal.group_id == group_id, Seal.created_at >= since, Seal.created_at < until)
                         .order_by(Seal.seq)).all()
    is_correction = Proposal.kind.in_(CORRECTIONS)   # type: ignore[attr-defined]
    proposals = session.exec(select(Proposal).where(Proposal.group_id == group_id, is_correction,
                                                    Proposal.created_at >= since, Proposal.created_at < until)
                             .order_by(Proposal.created_at)).all()
    corrections = []
    for p in proposals:
        votes = [s.decision for s in session.exec(select(Signature).where(Signature.proposal_id == p.id)).all()]
        corrections.append(CorrectionRow(p.created_at.astimezone(zone(tz)).date(), p.kind, p.status,
                                         describe(session, p).show, votes.count("approve"), votes.count("reject")))
    return AuditPack(group_name, start, end, check_books(session, group_id, rp_id),
                     trial_balance(session, group_id, end),
                     annual_accounts(session, group_id, start, end, group_name=group_name, tz=tz),
                     general_ledger(session, group_id, start, end, tz=tz),
                     [SealRow(s.seq, f"{m.number}", m.date, s.payload_hash, s.prev_seal_hash) for s, m in seals],
                     corrections, chain_head(session, group_id), tz)


def _body_of(html: str) -> str:
    """The annual accounts' sections, without their own page and footer."""
    inner = html.split("<body>", 1)[1].rsplit('<div class="box">', 1)[0]
    return inner.split("</p>", 1)[1]        # drop its title and subtitle


def audit_html(a: AuditPack) -> str:
    problem = "" if a.check.ok else f" · pehli gadbad: {esc(a.check.problem)} (entry {esc(a.check.seq)})"
    check = (f"<p><b>Hisaab ki jaanch: {'sab theek' if a.check.ok else 'GADBAD'}</b> · {a.check.entries} entries, "
             f"{a.check.seals} seal{problem}</p>")
    trial = table(["Khaata", "Naam", "Debit", "Credit"], [[c, n, money(d), money(cr)] for c, n, d, cr in a.trial.rows],
                  numeric=(2, 3), total=["", "Kul", money(a.trial.total_debit), money(a.trial.total_credit)])
    ledgers = "".join(
        f"<h3>{esc(lg.code)} · {esc(lg.name)}</h3>"
        + table(["Tareekh", "Entry", "Kya", "Debit", "Credit", "Baaki"],
                [["", "", "Shuru mein", "", "", money(lg.opening)],
                 *[[day(r.day), r.seq, r.narration or r.kind, money(r.debit), money(r.credit), money(r.balance)]
                   for r in lg.rows]],
                numeric=(3, 4, 5), total=["", "", "Aakhir mein", money(lg.total_debit), money(lg.total_credit),
                                          money(lg.closing)])
        for lg in a.ledgers)
    seals = table(["Seal", "Baithak", "Tareekh", "Hash", "Pichhla hash"],
                  [[s.seq, s.meeting, day(s.on), s.payload_hash, s.prev_hash] for s in a.seals])
    corrections = (table(["Tareekh", "Kya", "Haal", "Vivaran", "Haan", "Na"],
                         [[day(c.on), c.kind, c.status, c.what, c.approve, c.reject] for c in a.corrections])
                   if a.corrections else "<p>Is samay mein koi sudhaar nahi.</p>")
    body = (section("Hisaab ki jaanch", check) + section(f"Trial balance, {day(a.end)}", trial)
            + _body_of(annual_html(a.accounts)) + section("Sudhaar ka record", corrections)
            + section("Seal", seals) + section("Har khaate ka len-den", ledgers))
    return page(title="Audit ke kaagaz", group=a.group, subtitle=f"{day(a.start)} se {day(a.end)} tak", body=body,
                chain=a.chain, made=now().astimezone(zone(a.tz)))
