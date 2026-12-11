"""The meeting record banks and VOs ask to see: who came, what each member paid, the group's own
money, every decision with who signed it and how, the cash count, and the seal."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlmodel import Session, select

from ..core.time import INDIA_TZ, now, zone
from ..ledger.models import Seal
from ..ledger.seals import chain_head
from .layout import day, esc, money, page, section, table

KINDS = {"meeting_open": "Baithak kholi", "meeting_seal": "Baithak band aur seal", "loan": "Loan",
         "withdrawal": "Bachat nikaasi", "correction": "Sudhaar", "bank_withdrawal": "Bank se nikaasi",
         "bank_transfer": "Bank transfer", "group_payment": "Samooh ka kharcha"}
STATUSES = {"executed": "Lagu hua", "approved": "Manzoor", "rejected": "Na-manzoor", "expired": "Samay nikal gaya",
            "pending": "Baaki", "failed": "Nahi hua", "draft": "Baaki"}


@dataclass(frozen=True)
class MemberLine:
    name: str
    present: bool
    late: bool
    reason: str
    savings: int
    repayment: int
    fine: int


@dataclass(frozen=True)
class Decision:
    kind: str
    status: str
    for_member: str
    signatures: list[tuple[str, str, str, datetime]]      # (name, post, decision, when)


@dataclass(frozen=True)
class Minutes:
    group: str
    number: int
    date: object
    status: str
    summary: dict
    members: list[MemberLine]
    decisions: list[Decision]
    seal: tuple[int, str] | None
    chain: tuple[int, str]
    tz: str = INDIA_TZ


def meeting_minutes(session: Session, meeting, *, group_name: str, tz: str = INDIA_TZ) -> Minutes:
    from ..approvals.models import Proposal, Signature
    from ..identity.models import PersonRecord
    from ..ledger.engine import CONFIRMED, Entry, field_totals
    from ..meetings.attendance import marks_of
    from ..meetings.seal import meeting_summary
    from ..models import Member, Transaction

    members = session.exec(select(Member).where(Member.group_id == meeting.group_id).order_by(Member.name_roman)).all()
    names = {m.id: m.name_roman for m in members}
    marks = marks_of(session, meeting)
    rows = session.exec(select(Transaction).where(Transaction.meeting_id == meeting.id,
                                                  Transaction.status == CONFIRMED)).all()
    lines = []
    for m in members:
        mark = marks.get(m.id)
        paid = field_totals([Entry(r.type, r.amount, r.status) for r in rows if r.member_id == m.id])
        if mark is None and not any(paid.values()):
            continue
        lines.append(MemberLine(m.name_roman, bool(mark and mark.present), bool(mark and mark.late),
                                mark.reason if mark else "", paid["savings"], paid["repayment"], paid["fine"]))
    decisions = []
    for p in session.exec(select(Proposal).where(Proposal.meeting_id == meeting.id).order_by(Proposal.created_at)).all():
        signed = session.exec(select(Signature, PersonRecord).join(PersonRecord, PersonRecord.id == Signature.person_id)  # type: ignore[arg-type]
                              .where(Signature.proposal_id == p.id).order_by(Signature.signed_at)).all()
        decisions.append(Decision(p.kind, p.status, names.get(p.for_member_id or "", ""),
                                  [(person.name, s.role, s.decision, s.signed_at) for s, person in signed]))
    seal = session.exec(select(Seal).where(Seal.meeting_id == meeting.id)).first()
    return Minutes(group_name, meeting.number, meeting.date, meeting.status, meeting_summary(session, meeting), lines,
                   decisions, (seal.seq, seal.payload_hash) if seal else None, chain_head(session, meeting.group_id), tz)


def minutes_html(m: Minutes) -> str:
    s, local = m.summary, zone(m.tz)
    present = sum(1 for x in m.members if x.present)
    people = table(["Sadasya", "Haazir", "Bachat", "Kisht", "Jurmana", "Kaaran"],
                   [[x.name, ("Haan, der se" if x.late else "Haan") if x.present else "Nahi", money(x.savings),
                     money(x.repayment), money(x.fine), x.reason] for x in m.members],
                   numeric=(2, 3, 4), total=["Kul", f"{present} haazir", money(sum(x.savings for x in m.members)),
                                             money(sum(x.repayment for x in m.members)),
                                             money(sum(x.fine for x in m.members)), ""])
    totals = s["totals"]
    heads = table(["Mad", "Rakam"], [["Bachat", money(totals["savings"])], ["Byaaj", money(totals["interest"])],
                                     ["Mool (loan wapsi)", money(totals["principal"])], ["Jurmana", money(totals["fine"])]],
                  numeric=(1,), total=["Kul jama", money(s["collected"])])
    group_money = table(["Kis tarah", "Rakam", "Byaaj", "Kaise"],
                        [[g["kind"], money(g["amount"]), money(g["interest"]) if g["interest"] else "", g["mode"]]
                         for g in s["group_transactions"]], numeric=(1, 2)) if s["group_transactions"] else "<p>Koi nahi.</p>"
    cash = table(["", "Rakam"], [["Nakad aaya", money(s["cash"]["in"])], ["Nakad gaya", money(s["cash"]["out"])],
                                 ["Hona chahiye tha", money(s["cash_expected"])], ["Gina gaya", money(s["counted_cash"])],
                                 ["Bank mein aaya", money(s["bank"]["in"])], ["Bank se gaya", money(s["bank"]["out"])]],
                 numeric=(1,))
    if s.get("cash_reason"):
        cash += f"<p>Fark ka kaaran: {esc(s['cash_reason'])}</p>"
    decided = "".join(
        f"<p><b>{esc(KINDS.get(d.kind, d.kind))}</b>{' · ' + esc(d.for_member) if d.for_member else ''}"
        f" · {esc(STATUSES.get(d.status, d.status))}</p>"
        + (table(["Kisne", "Pad", "Faisla", "Kab"],
                 [[n, post, "Haan" if dec == "approve" else "Nahi", when.astimezone(local).strftime("%d-%m-%Y %H:%M")]
                  for n, post, dec, when in d.signatures]) if d.signatures else "")
        for d in m.decisions) or "<p>Koi faisla nahi.</p>"
    sealed = (f'<div class="box">Seal {m.seal[0]}: <span class="hash">{esc(m.seal[1])}</span></div>'
              if m.seal else '<div class="box">Yeh baithak abhi seal nahi hui.</div>')
    reason = f"<p>Do padadhikariyon se khuli: {esc(s['opening_reason'])}</p>" if s.get("opening_reason") else ""
    body = (reason + section("Haaziri aur jama", people) + section("Mad ke hisaab se", heads)
            + section("Samooh ka paisa", group_money) + section("Nakad aur bank", cash)
            + section("Faisle aur hastakshar", decided) + sealed + _notes(s))
    return page(title=f"Baithak {m.number} ka vivaran", group=m.group, subtitle=day(m.date), body=body,
                chain=m.chain, made=now().astimezone(local))


def _notes(summary: dict) -> str:
    if not summary.get("notes_hash"):
        return ""
    return f'<div class="box">Manzoor notes ka hash: <span class="hash">{esc(summary["notes_hash"])}</span></div>'

