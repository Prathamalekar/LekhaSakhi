"""`monthly_report`: one month of a group for the VO and the block: its meetings and attendance, the
money in and out (the ledger's receipts and payments, so the totals are the books' own), what it
holds at the month's end, and its loans with members, late ones among them."""

from __future__ import annotations

from calendar import monthrange
from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlmodel import Session, select

from ..core.phrases import Line, count_line, say
from ..core.time import INDIA_TZ, now, zone
from ..ledger.positions import account_balances
from ..ledger.seals import chain_head
from ..ledger.statements import BalanceSheet, ReceiptsAndPayments, balance_sheet, receipts_and_payments
from ..loans.repayment import loans_of, member_overdue
from ..meetings.attendance import present_ids
from ..meetings.models import Meeting
from ..registry.members import members_of
from ..voice.readback import month_line
from .layout import day, money, page, section, table
from .scorecard import on_roll

HELD = ("open", "closed", "sealed")     # it took place: money was taken or the books closed


@dataclass(frozen=True)
class MonthlyReport:
    group: str
    start: date
    end: date
    members: int                    # on the roll at the month's end
    meetings: int                   # held in the month
    sealed: int
    attendance: float | None        # members present on average, as a share
    money: ReceiptsAndPayments
    balance: BalanceSheet
    loans_out: int                  # loan principal with members at the month's end
    borrowers: int
    late_borrowers: int
    late_amount: int                # interest and principal of instalments due before the month's end, unpaid
    chain: tuple[int, str]
    tz: str = INDIA_TZ

    def facts(self) -> dict[str, Any]:
        return {"month": self.start.strftime("%Y-%m"), "start": self.start.isoformat(), "end": self.end.isoformat(),
                "members": self.members, "meetings": self.meetings, "sealed": self.sealed,
                "attendance": self.attendance,
                "opening": self.money.opening, "received": self.money.total_receipts, "paid": self.money.total_payments,
                "closing": self.money.closing, "loans_out": self.loans_out, "borrowers": self.borrowers,
                "late_borrowers": self.late_borrowers, "late_amount": self.late_amount}

    def line(self) -> Line:
        return say("monthly_summary", month=month_line(self.start), meetings=count_line(self.meetings),
                   received=self.money.total_receipts, paid=self.money.total_payments, closing=self.money.closing,
                   late=count_line(self.late_borrowers))


def month_of(month: str | None, today: date) -> tuple[date, date]:
    """'2026-11' -> its first and last day; none -> the month before today's."""
    if month:
        first = date.fromisoformat(f"{month}-01")
    else:
        first = date(today.year - (today.month == 1), (today.month - 2) % 12 + 1, 1)
    return first, date(first.year, first.month, monthrange(first.year, first.month)[1])


def monthly_report(session: Session, group_id: str, start: date, end: date, *, group_name: str,
                   tz: str = INDIA_TZ) -> MonthlyReport:
    members = members_of(session, group_id)
    took_place = Meeting.status.in_(HELD)   # type: ignore[attr-defined]
    held = session.exec(select(Meeting).where(Meeting.group_id == group_id, Meeting.date >= start, Meeting.date <= end,
                                              took_place, Meeting.type == "regular").order_by(Meeting.date)).all()
    shares = [len(present_ids(session, m)) / n for m in held if (n := on_roll(members, m.date))]
    loans_out = sum(amount for account, amount in account_balances(session, group_id, end, tz)
                    if account.head == "loan")
    borrowers = {loan.member_id for loan in loans_of(session, group_id)}
    late = [o for m in borrowers if (o := member_overdue(session, group_id, m, end)).days_late > 0]
    return MonthlyReport(group_name, start, end, on_roll(members, end), len(held),
                         sum(1 for m in held if m.status == "sealed"),
                         round(sum(shares) / len(shares), 2) if shares else None,
                         receipts_and_payments(session, group_id, start, end, tz),
                         balance_sheet(session, group_id, end, tz), loans_out, len(borrowers), len(late),
                         sum(o.amount for o in late), chain_head(session, group_id), tz)


def monthly_html(r: MonthlyReport) -> str:
    rp = r.money
    attendance = "" if r.attendance is None else f"{round(r.attendance * 100)}%"
    facts = table(["", ""], [["Sadasya (mahine ke aakhir mein)", r.members], ["Baithak hui", r.meetings],
                             ["Seal hui", r.sealed], ["Ausat haaziri", attendance]])
    money_in = table(["Aaya", "Rakam"], [[x.name, money(x.amount)] for x in rp.receipts], numeric=(1,),
                     total=["Kul", money(rp.total_receipts)])
    money_out = table(["Gaya", "Rakam"], [[x.name, money(x.amount)] for x in rp.payments], numeric=(1,),
                      total=["Kul", money(rp.total_payments)])
    cash = table(["", "Rakam"], [["Shuru mein nakad aur bank", money(rp.opening)],
                                 ["Aakhir mein nakad aur bank", money(rp.closing)]], numeric=(1,))
    loans = table(["", ""], [["Sadasyon ke paas loan", money(r.loans_out)], ["Loan wali sadasya", r.borrowers],
                             ["Jinki kisht der se", r.late_borrowers], ["Der wali rakam", money(r.late_amount)]])
    checks = f"<p>Hisaab milta hai: {'haan' if rp.ties else 'NAHI'}</p>"
    body = (section("Baithak", facts) + section("Paisa aaya aur gaya", money_in + money_out + cash + checks)
            + section("Loan", loans))
    return page(title="Mahine ki report", group=r.group, subtitle=f"{day(r.start)} se {day(r.end)} tak", body=body,
                chain=r.chain, made=now().astimezone(zone(r.tz)))
