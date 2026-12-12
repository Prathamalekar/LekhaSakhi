"""Year-end statements: receipts and payments, income and expenditure, and the balance sheet on the
last day, from the ledger's own statements. Signed off in the year-end meeting."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from sqlmodel import Session

from ..core.time import INDIA_TZ, now, zone
from ..ledger.seals import chain_head
from ..ledger.statements import (BalanceSheet, IncomeAndExpenditure, ReceiptsAndPayments, StatementLine,
                                 balance_sheet, income_and_expenditure, receipts_and_payments)
from .layout import day, money, page, section, table


@dataclass(frozen=True)
class AnnualAccounts:
    group: str
    start: date
    end: date
    receipts: ReceiptsAndPayments
    income: IncomeAndExpenditure
    balance: BalanceSheet
    chain: tuple[int, str]
    tz: str = INDIA_TZ


def financial_year(on: date) -> tuple[date, date]:
    """India's financial year (1 April to 31 March) that `on` falls in."""
    first = on.year if on.month >= 4 else on.year - 1
    return date(first, 4, 1), date(first + 1, 3, 31)


def annual_accounts(session: Session, group_id: str, start: date, end: date, *, group_name: str,
                    tz: str = INDIA_TZ) -> AnnualAccounts:
    return AnnualAccounts(group_name, start, end, receipts_and_payments(session, group_id, start, end, tz),
                          income_and_expenditure(session, group_id, start, end, tz), balance_sheet(session, group_id, end, tz),
                          chain_head(session, group_id), tz)


def _rows(lines: list[StatementLine]) -> list[list[object]]:
    return [[line.name, money(line.amount)] for line in lines]


def annual_html(a: AnnualAccounts) -> str:
    rp, ie, bs = a.receipts, a.income, a.balance
    receipts = table(["Aay (receipts)", "Rakam"], [["Shuru mein nakad aur bank", money(rp.opening)], *_rows(rp.receipts)],
                     numeric=(1,), total=["Kul", money(rp.opening + rp.total_receipts)])
    payments = table(["Kharch (payments)", "Rakam"], [*_rows(rp.payments), ["Aakhir mein nakad aur bank", money(rp.closing)]],
                     numeric=(1,), total=["Kul", money(rp.total_payments + rp.closing)])
    income = table(["Aamdani (income)", "Rakam"], _rows(ie.income), numeric=(1,), total=["Kul", money(ie.total_income)])
    spent = table(["Kharcha (expenditure)", "Rakam"], _rows(ie.expenditure), numeric=(1,),
                  total=["Kul", money(ie.total_expenditure)])
    result = f"<p><b>{'Bachat (surplus)' if ie.surplus >= 0 else 'Ghaata (deficit)'}: {money(abs(ie.surplus))}</b></p>"
    owed = table(["Dena (liabilities aur poonji)", "Rakam"], [*_rows(bs.liabilities), *_rows(bs.equity)], numeric=(1,),
                 total=["Kul", money(bs.total_liabilities + bs.total_equity)])
    owned = table(["Paas mein (assets)", "Rakam"], _rows(bs.assets), numeric=(1,), total=["Kul", money(bs.total_assets)])
    checks = (f"<p>Receipts aur payments milte hain: {'haan' if rp.ties else 'NAHI'} · "
              f"Balance sheet barabar: {'haan' if bs.balanced else 'NAHI'}</p>")
    body = (section("Receipts aur payments", receipts + payments) + section("Aamdani aur kharcha", income + spent + result)
            + section(f"Balance sheet, {day(bs.on)}", owned + owed) + checks)
    return page(title="Saal ka hisaab", group=a.group, subtitle=f"{day(a.start)} se {day(a.end)} tak", body=body,
                chain=a.chain, made=now().astimezone(zone(a.tz)))
