"""Her passbook: each of her accounts (savings by type, her loan) entry by entry over a period, what
she paid in interest and fines, and one sentence that says it to her. Only she and the people who
keep the books may ask for it (routes.access)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from sqlmodel import Session, select

from ..core.phrases import Line, say
from ..core.time import INDIA_TZ, now, zone
from ..ledger.books import AccountLedger, account_ledgers
from ..ledger.models import Account
from ..ledger.seals import chain_head
from ..voice.readback import date_line
from .layout import day, esc, money, page, section, table

ORDER = {"savings": 0, "loan": 1}          # her savings first, then her loan, then anything else


@dataclass(frozen=True)
class Passbook:
    member_id: str
    name: tuple[str, str]                  # (Devanagari, Roman)
    group: str
    start: date
    end: date
    accounts: list[AccountLedger]
    savings: int                           # all her savings accounts at the end
    loan: int                              # her loan at the end
    interest_paid: int                     # in meetings within the period
    fines_paid: int
    chain: tuple[int, str]
    tz: str = INDIA_TZ

    def line(self) -> Line:
        return say("report_passbook", name=self.name, start=date_line(self.start, year=True), end=date_line(self.end, year=True),
                   savings=self.savings, loan=self.loan, interest=self.interest_paid, fine=self.fines_paid)


def _paid(session: Session, member_id: str, start: date, end: date) -> dict[str, int]:
    from ..meetings.models import Meeting
    from ..models import Transaction

    rows = session.exec(select(Transaction.type, Transaction.amount)
                        .join(Meeting, Meeting.id == Transaction.meeting_id)  # type: ignore[arg-type]
                        .where(Transaction.member_id == member_id, Transaction.status == "confirmed",
                               Meeting.date >= start, Meeting.date <= end)).all()
    out: dict[str, int] = {}
    for kind, amount in rows:
        out[kind] = out.get(kind, 0) + amount
    return out


def member_passbook(session: Session, member, start: date, end: date, *, group_name: str,
                    tz: str = INDIA_TZ) -> Passbook:
    from ..routes.common import name_of

    accounts = sorted(session.exec(select(Account).where(Account.group_id == member.group_id,
                                                         Account.member_id == member.id)).all(),
                      key=lambda a: (ORDER.get(a.head, 9), a.code))
    ledgers = [x for x in account_ledgers(session, member.group_id, list(accounts), start, end, tz)
               if x.rows or x.opening or x.closing]               # an account never used stays off the page
    heads = {a.code: a.head for a in accounts}
    paid = _paid(session, member.id, start, end)
    return Passbook(member.id, name_of(member), group_name, start, end, ledgers,
                    savings=sum(x.closing for x in ledgers if heads[x.code] == "savings"),
                    loan=sum(x.closing for x in ledgers if heads[x.code] == "loan"),
                    interest_paid=paid.get("interest", 0), fines_paid=paid.get("fine", 0),
                    chain=chain_head(session, member.group_id), tz=tz)


def passbook_html(book: Passbook) -> str:
    summary = table(["", "Rakam"], [["Kul bachat", money(book.savings)], ["Baaki loan", money(book.loan)],
                                    ["Byaaj diya (is samay mein)", money(book.interest_paid)],
                                    ["Jurmana diya (is samay mein)", money(book.fines_paid)]], numeric=(1,))
    parts = [f'<p lang="hi">{esc(book.line().speak)}</p>', section("Saransh", summary)]
    for ledger in book.accounts:
        rows = [[day(r.day), r.seq, r.narration, money(r.debit) if r.debit else "", money(r.credit) if r.credit else "",
                 money(r.balance)] for r in ledger.rows]
        parts.append(section(ledger.name, table(
            ["Tareekh", "Entry", "Vivaran", "Debit", "Credit", "Baaki"],
            [["", "", "Shuru ka baaki", "", "", money(ledger.opening)], *rows],
            numeric=(3, 4, 5), total=["", "", "Aakhir ka baaki", money(ledger.total_debit),
                                      money(ledger.total_credit), money(ledger.closing)])))
    return page(title=f"Paasbook: {book.name[1]}", group=book.group,
                subtitle=f"{day(book.start)} se {day(book.end)} tak", body="".join(parts), chain=book.chain,
                made=now().astimezone(zone(book.tz)))
