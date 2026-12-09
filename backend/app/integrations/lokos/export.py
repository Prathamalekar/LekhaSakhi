"""LokOS exports: workbooks in LokOS's layout for the bookkeeper or the state to upload.

    lokos_export_cutoff(group, on)     the member cut-off sheet (savings by type, every running
                                       loan) and the SHG's own balances, at the end of a day
    lokos_export_meeting(meeting)      one meeting in LokOS's four menus: attendance, member
                                       transactions, group transactions, bank and cash box
    lokos_export_profiles(group)       the SHG profile, members, bank accounts, office bearers

Everything is read from the books and the registry; nothing here writes. Amounts come from the
journal, so a workbook's totals are the books' totals: the member sheet's savings and loans
equal the members' positions on that day, and each meeting's bank and cash rows run from
opening to closing. Account numbers leave masked (XXXX1234) and no ID number leaves at all: the
bookkeeper types those into LokOS from the documents.
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from sqlmodel import Session

from ...core.errors import fail
from ...core.time import today
from ...ledger.accounts import (BANK, CASH, EARNINGS, GRANTS, INTEREST_PAID, INVESTMENT, REVOLVING_FUND, WRITE_OFF,
                               loan_code)
from ...ledger.chain import entries_with_lines
from ...ledger.dates import entry_day
from ...ledger.models import ASSET, EQUITY, EXPENSE, INCOME, JournalEntry
from ...ledger.positions import account_balances, positions
from .mapping import Mapping, label_of, lokos_mapping, render
from .xlsx import workbook_bytes

UPI_ENTRY = "upi"
# LokOS's member screens, in the order of its meeting menu (rows of one entry follow it).
MEMBER_SCREENS = ("compulsory_savings", "voluntary_savings", "loan_repayment", "other_receipts", "other_payments",
                  "loan_disbursement", "saving_withdrawal", "adjustment")
LOCAL_SAVINGS_COLUMNS = ("compulsory", "voluntary", "health_savings", "food_security_savings")
INSTITUTION_OF = {"borrowing:vo": "VO", "borrowing:clf": "CLF", "borrowing:bank": "Bank"}
GROUP_RECEIPT_TYPE = {"income:bank_interest": "bank_interest", "income:other": "other_income",
                      "income:interest": "interest_income", "income:fine": "fine"}
EXPENSE_TYPE = {"expense:general": "expense", "expense:bank_charges": "bank_charges",
                "expense:interest": "interest_paid", "expense:written_off": "write_off"}


@dataclass
class Export:
    """A workbook and the rows it was drawn from, by sheet key (for read-back and tests)."""
    filename: str
    content: bytes
    sheets: dict[str, list[dict[str, Any]]] = field(default_factory=dict)


# ---- Shared --------------------------------------------------------------------------------------

def _is_liquid(code: str) -> bool:
    return code in (CASH, BANK) or code.startswith("bank:")


def _is_bank(code: str) -> bool:
    return code == BANK or code.startswith("bank:")


def percent_text(rate_num: int, rate_den: int) -> int | str:
    """A schedule's rate (per month, as rate_num / rate_den) as percent a year: 12, or "11.5"."""
    bp = rate_num * 12 * 10_000 // rate_den
    return bp_text(bp)


def bp_text(bp: int) -> int | str:
    """Hundredths of a percent as percent: 1200 -> 12, 1150 -> "11.5"."""
    if bp % 100 == 0:
        return bp // 100
    return f"{bp // 100}.{bp % 100:02d}".rstrip("0")


def _book(mapping: Mapping, name: str, filename: str, rows: dict[str, list[dict[str, Any]]],
          context: dict[str, str]) -> Export:
    sheets = [render(mapping, s, rows.get(s.key, []), context=context) for s in mapping.workbooks[name]]
    return Export(filename, workbook_bytes(sheets), rows)


def _numbered(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{"sn": i, **r} for i, r in enumerate(rows, start=1)]


def _safe(text: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in text)[:40] or "shg"


@dataclass(frozen=True)
class BankLabel:
    bank_name: str
    account: str | None
    key: str                    # one per bank account: its codes share it


def bank_labels(session: Session, group_id: str) -> dict[str, BankLabel]:
    """Each bank posting code (bank, bank:<id>) and the account it is: the primary account's
    money is the books' plain `bank` as well as its own code."""
    from ...bank.transactions import book_codes
    from ...registry.bank_accounts import accounts_of, masked

    out: dict[str, BankLabel] = {}
    for account in accounts_of(session, group_id):
        label = BankLabel(account.bank_name, masked(account.number_last4), account.id)
        for code in book_codes(account):
            out[code] = label
    return out


def _bank_label(labels: dict[str, BankLabel], code: str) -> BankLabel:
    return labels.get(code) or BankLabel("Bank", None, code)


# ---- Cut-off -----------------------------------------------------------------------------------

def _sheet_loans(session: Session, group_id: str, on: date) -> dict[str, list[dict[str, Any]]]:
    """The running loans a verified cut-off sheet brought in, by member, oldest first; only once
    the sheet had reached the books by that day."""
    from ...registry.cutoff_import import rows_of, verified_sheet

    sheet = verified_sheet(session, group_id)
    if sheet is None or sheet.verified_at is None or entry_day(sheet.verified_at) > on:
        return {}
    return {r["member_id"]: sorted(r["loans"], key=lambda x: x["disbursed_on"]) for r in rows_of(sheet)}


def _emi(slots) -> int | None:
    paying = [s for s in slots if s.principal]
    return paying[0].principal + paying[0].interest if paying else None


def member_loan_rows(session: Session, group_id: str, member_id: str, on: date,
                     from_sheet: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int, int]:
    """Her running loans at the end of `on` as cut-off rows, and her closed loans (count, amount).

    Loans from the loans module come with their schedule and what each instalment was paid
    (loans.repayment). Loans from before the app are one principal in the books ("legacy"); a
    cut-off sheet says which loans made it up, so what has been repaid since is placed on them
    oldest first, and on what was overdue before anything else. Legacy principal no sheet
    explains is one row, "Opening balance"."""
    from ...loans.repayment import member_loans, overdue_in
    from ...loans.requests import get_request

    mine = member_loans(session, group_id, member_id, until=on)
    rows: list[dict[str, Any]] = []
    closed, closed_amount = 0, 0
    for state in mine.loans:
        loan = state.loan
        if state.reversed or state.schedule is None or entry_day(loan.created_at) > on:
            continue
        if state.written_off or state.outstanding == 0:
            closed, closed_amount = closed + 1, closed_amount + loan.amount
            continue
        slots = state.live_slots()
        late = overdue_in(slots, on)
        purpose = get_request(session, loan.request_id).purpose if loan.request_id else ""
        rows.append({
            "loan_date": entry_day(loan.created_at), "loan_account_no": None, "loan_amount": loan.amount,
            "loan_rate_per_year": percent_text(state.schedule.rate_num, state.schedule.rate_den),
            "loan_instalments": len(slots) or None, "loan_emi": _emi(slots),
            "loan_first_repayment_month": slots[0].due_on.strftime("%m-%Y") if slots else None,
            "loan_purpose": purpose, "loan_repaid_principal": loan.amount - state.outstanding,
            # Interest paid on this schedule's instalments (after a reschedule, the new schedule's).
            "loan_repaid_interest": sum(s.paid_interest for s in state.slots),
            "loan_outstanding": state.outstanding, "loan_overdue_principal": late.principal,
            "loan_overdue_interest": late.interest})

    at_cutoff = sum(x["outstanding"] for x in from_sheet)
    repaid_since = max(0, at_cutoff - mine.legacy)
    left_on_sheet = 0
    for x in from_sheet:
        pay = min(repaid_since, x["outstanding"])
        repaid_since -= pay
        outstanding = x["outstanding"] - pay
        if outstanding == 0:
            closed, closed_amount = closed + 1, closed_amount + x["amount"]
            continue
        left_on_sheet += outstanding
        rows.append({
            "loan_date": date.fromisoformat(x["disbursed_on"]), "loan_account_no": None, "loan_amount": x["amount"],
            "loan_rate_per_year": x["rate_percent_per_month"] * 12, "loan_instalments": x["instalments"],
            "loan_emi": None, "loan_first_repayment_month": None, "loan_purpose": x["purpose"],
            "loan_repaid_principal": x["amount"] - outstanding, "loan_repaid_interest": None,
            "loan_outstanding": outstanding, "loan_overdue_principal": min(max(0, x["overdue"] - pay), outstanding),
            "loan_overdue_interest": None})
    unexplained = mine.legacy - left_on_sheet
    if unexplained > 0:
        rows.append({"loan_purpose": "Opening balance", "loan_outstanding": unexplained})
    return rows, closed, closed_amount


def cutoff_member_rows(session: Session, group_id: str, on: date) -> list[dict[str, Any]]:
    from ...registry.members import members_of

    held = positions(session, group_id, on)
    sheet_loans = _sheet_loans(session, group_id, on)
    rows: list[dict[str, Any]] = []
    sn = 0
    for m in members_of(session, group_id):
        if m.joined_on is not None and m.joined_on > on:
            continue
        p = held.get(m.id)
        savings = dict(p.savings) if p else {}
        loans, closed, closed_amount = member_loan_rows(session, group_id, m.id, on, sheet_loans.get(m.id, []))
        has_balance = any(savings.values()) or bool(loans)
        if m.status != "active" and not has_balance:
            continue
        sn += 1
        own = {"member_name": m.name_roman, "member_code": m.lokos_code}
        first = {"sn": sn, **own, "compulsory_savings": savings.pop("compulsory", 0),
                 "voluntary_savings": savings.pop("voluntary", 0),
                 "health_savings": savings.pop("health_savings", 0),
                 "food_security_savings": savings.pop("food_security_savings", 0),
                 "other_savings": sum(savings.values()), "closed_loans": closed, "closed_loan_amount": closed_amount}
        rows.append({**first, **(loans[0] if loans else {})})
        rows += [{**own, **loan} for loan in loans[1:]]
    return rows


def cutoff_group_rows(session: Session, group_id: str, on: date) -> list[dict[str, Any]]:
    """The SHG's own balances: what it holds and has lent, and what it owes and owns. The two
    totals are equal, as every balance sheet's are."""
    labels = bank_labels(session, group_id)
    cash, banks, assets = 0, defaultdict(int), defaultdict(int)
    member_savings = dividend = surplus = revolving = grants = 0
    borrowings: dict[str, int] = defaultdict(int)
    for account, amount in account_balances(session, group_id, on):
        code = account.code
        if code == CASH:
            cash += amount
        elif _is_bank(code):
            banks[_bank_label(labels, code)] += amount
        elif account.kind == ASSET:
            assets["investments" if code == INVESTMENT else "member_loans"] += amount
        elif account.head == "savings":
            member_savings += amount
        elif account.head == "dividend_payable":
            dividend += amount
        elif code in INSTITUTION_OF or account.head == "borrowing":
            borrowings[INSTITUTION_OF.get(code, "Others")] += amount
        elif code == REVOLVING_FUND:
            revolving += amount
        elif code == GRANTS:
            grants += amount
        elif account.kind in (EQUITY, INCOME):
            surplus += amount
        elif account.kind == EXPENSE:
            surplus -= amount
        else:                                     # a liability with no LokOS head of its own
            borrowings["Others"] += amount
    rows: list[dict[str, Any]] = [{"head": "cash_in_hand", "amount": cash}]
    rows += [{"head": "cash_at_bank", "detail": " ".join(x for x in (label.bank_name, label.account) if x),
              "amount": amount} for label, amount in banks.items()]
    rows += [{"head": "investments", "amount": assets["investments"]},
             {"head": "member_loans", "amount": assets["member_loans"]}]
    total_assets = cash + sum(banks.values()) + sum(assets.values())
    rows.append({"head": "total_assets", "amount": total_assets})
    rows += [{"head": "member_savings", "amount": member_savings}, {"head": "dividend_payable", "amount": dividend}]
    rows += [{"head": "borrowings", "detail": who, "amount": amount} for who, amount in sorted(borrowings.items())]
    rows += [{"head": "revolving_fund", "amount": revolving}, {"head": "grants", "amount": grants},
             {"head": "surplus", "amount": surplus}]
    rows.append({"head": "total_funds",
                 "amount": member_savings + dividend + sum(borrowings.values()) + revolving + grants + surplus})
    return rows


def lokos_export_cutoff(session: Session, group_id: str, on: date | None = None) -> Export:
    """`lokos_export_cutoff`: the cut-off workbook for a group, at the end of a day (today by default)."""
    from ...registry.shg_vo_clf import get_group

    on = on or today()
    if on > today():
        fail("lokos_date_ahead", "lokos_date_ahead", 422)
    group = get_group(session, group_id)
    mapping = lokos_mapping()
    rows = {"members": cutoff_member_rows(session, group_id, on), "group": cutoff_group_rows(session, group_id, on)}
    context = {"group_code": group.lokos_code or "", "group_name": group.name,
               "on": on.strftime(mapping.date_format)}
    name = f"lokos-cutoff-{_safe(group.lokos_code or group.name)}-{on.isoformat()}.xlsx"
    return _book(mapping, "cutoff", name, rows, context)


# ---- One meeting -------------------------------------------------------------------------------

@dataclass(frozen=True)
class Detail:
    """What the meeting's own records add to a journal entry: mode, institution, reference."""
    mode: str | None = None
    institution: str | None = None
    reference: str | None = None


def entry_details(session: Session, meeting) -> dict[str, Detail]:
    from ...bank.transactions import transactions_of
    from ...loans.group_loans import borrowings_of
    from ...meetings.group_transactions import of_meeting

    out: dict[str, Detail] = {}
    for g in of_meeting(session, meeting):
        if g.entry_id:
            out[g.entry_id] = Detail(g.mode, g.institution or None, g.reference or None)
    for b in transactions_of(session, meeting.group_id):
        if b.entry_id and b.meeting_id == meeting.id:
            out[b.entry_id] = Detail(b.mode or None, None, b.cheque_no or b.reference or None)
    for loan in borrowings_of(session, meeting.id):
        if loan.entry_id:
            out[loan.entry_id] = Detail(loan.mode, loan.institution, loan.reference or None)
    return out


def _money_of(entry: JournalEntry, lines, labels: dict[str, BankLabel], detail: Detail | None) -> dict[str, Any]:
    codes = [code for code, _, _ in lines if _is_liquid(code)]
    bank = next((c for c in codes if _is_bank(c)), None)
    if detail is not None and detail.mode:
        mode = detail.mode
    elif entry.kind == UPI_ENTRY:
        mode = "online"
    else:
        mode = "bank" if bank else ("cash" if CASH in codes else None)
    return {"mode": mode, "bank": _bank_label(labels, bank).account if bank and mode != "cash" else None,
            "reference": detail.reference if detail else None}


def member_entry_rows(entry: JournalEntry, lines, money: dict[str, Any]) -> list[dict[str, Any]]:
    """One member's entry as LokOS's member screens: savings, repayment, receipts, withdrawal,
    disbursement, payments. Anything with no LokOS screen (a write-off) is an adjustment."""
    member = entry.member_id or ""
    net: dict[str, int] = defaultdict(int)          # credit minus debit, by account
    for code, d, c in lines:
        net[code] += c - d
    rows: list[dict[str, Any]] = []
    done = {CASH, BANK}

    def add(screen: str, kind: str, amount: int, **more) -> None:
        rows.append({"screen": screen, "type": kind, "amount": amount, **money, **more})

    principal, interest = net[loan_code(member)], net["income:interest"]
    done |= {loan_code(member), "income:interest"}
    if WRITE_OFF in net:
        add("adjustment", "write_off", -net[WRITE_OFF], mode=None, bank=None)
        done.add(WRITE_OFF)
    else:
        if principal > 0 or interest > 0:
            add("loan_repayment", "loan", max(principal, 0) + max(interest, 0), principal=max(principal, 0),
                interest=max(interest, 0))
        if principal < 0:
            add("loan_disbursement", "loan", -principal)
        if interest < 0:
            add("adjustment", "interest_income", -interest)
    for code, amount in net.items():
        if code in done or _is_liquid(code) or amount == 0:
            continue
        parts = code.split(":")
        if parts[0] == "savings":
            kind = parts[1]
            if amount > 0:
                screen = {"compulsory": "compulsory_savings", "voluntary": "voluntary_savings"}.get(kind,
                                                                                                    "other_receipts")
                add(screen, kind, amount)
            else:
                add("saving_withdrawal", kind, -amount)
        elif code == "income:fine" and amount > 0:
            add("other_receipts", "fine", amount)
        elif code == "income:other" and amount > 0:
            add("other_receipts", "other_income", amount)
        elif parts[0] == "dividend" and amount < 0:
            add("other_payments", "dividend", -amount)
        else:
            add("adjustment", parts[0], abs(amount))
    return sorted(rows, key=lambda r: MEMBER_SCREENS.index(r["screen"]))


def group_entry_rows(entry: JournalEntry, lines, money: dict[str, Any], detail: Detail | None,
                     labels: dict[str, BankLabel]) -> list[dict[str, Any]]:
    """One of the group's own entries as LokOS's group screens."""
    net: dict[str, int] = defaultdict(int)          # debit minus credit, by account
    for code, d, c in lines:
        net[code] += d - c
    narration = entry.narration or None
    institution = detail.institution if detail else None
    rows: list[dict[str, Any]] = []

    def add(screen: str, kind: str, amount: int, **more) -> None:
        rows.append({"screen": screen, "type": kind, "amount": amount, "narration": narration,
                     "institution": institution, **money, **more})

    others = {code: amount for code, amount in net.items() if not _is_liquid(code) and amount}
    if not others:
        moved = sum(d for code, d, _ in lines if _is_liquid(code))
        banks = [code for code in net if _is_bank(code)]
        if CASH in net:
            add("cash_transfer", "cash_deposit" if net[CASH] < 0 else "cash_withdrawal", moved, mode=None)
        elif len(banks) == 2:
            src = next(code for code in banks if net[code] < 0)
            dst = next(code for code in banks if net[code] > 0)
            add("inter_bank_transfer", "transfer", moved, mode="bank",
                bank=f"{_bank_label(labels, src).account or src} -> {_bank_label(labels, dst).account or dst}")
        return rows
    repaid = {code: amount for code, amount in others.items() if code in INSTITUTION_OF and amount > 0}
    if repaid:
        interest = max(others.pop(INTEREST_PAID, 0), 0)
        for code, principal in repaid.items():
            others.pop(code)
            add("group_loan_repayment", "principal", principal + interest, principal=principal, interest=interest,
                institution=INSTITUTION_OF[code])
            interest = 0
    for code, amount in others.items():
        if code == INVESTMENT:
            add("group_investments" if amount > 0 else "receipt_income",
                "investment" if amount > 0 else "investment_returned", abs(amount))
        elif code in INSTITUTION_OF and amount < 0:
            add("new_borrowings", "borrowing", -amount, institution=INSTITUTION_OF[code])
        elif code in GROUP_RECEIPT_TYPE and amount < 0:
            add("receipt_income", GROUP_RECEIPT_TYPE[code], -amount)
        elif code == EARNINGS and amount < 0:
            add("receipt_income", "earnings", -amount)
        elif code in (GRANTS, REVOLVING_FUND) and amount < 0:
            add("fund_received", "grant" if code == GRANTS else "revolving_fund", -amount)
        elif code in EXPENSE_TYPE and amount > 0:
            add("expenditure", EXPENSE_TYPE[code], amount)
        else:
            add("adjustment", code.split(":")[0], abs(amount))
    return rows


def _members_on(members, marks, day: date):
    """Who was a member on the day: joined by then and not yet gone, or marked in the meeting."""
    return [m for m in members if m.id in marks or (
        (m.joined_on is None or m.joined_on <= day) and (m.left_on is None or m.left_on > day)
        and m.status in ("active",) + (("left", "deceased") if m.left_on else ()))]


def lokos_export_meeting(session: Session, meeting_id: str) -> Export:
    """`lokos_export_meeting`: one meeting as LokOS's meeting menus."""
    from ...loans.group_loans import borrowings_of
    from ...loans.repayment import loans_of, member_loans
    from ...loans.requests import requests_in_meeting
    from ...meetings.attendance import marks_of
    from ...meetings.lifecycle import get_meeting
    from ...meetings.states import SEALED
    from ...registry.members import members_of
    from ...registry.shg_vo_clf import get_group

    meeting = get_meeting(session, meeting_id)
    group = get_group(session, meeting.group_id)
    mapping = lokos_mapping()
    members = {m.id: m for m in members_of(session, group.id)}
    labels = bank_labels(session, group.id)
    entries = entries_with_lines(session, group.id, meeting_id=meeting.id)
    here = {e.id for e, _ in entries}
    undone_here = {e.reverses_id for e, _ in entries if e.reverses_id in here}
    details = entry_details(session, meeting)

    def who(member_id: str | None) -> dict[str, Any]:
        m = members.get(member_id or "")
        return {"member_name": m.name_roman if m else None, "member_code": m.lokos_code if m else None}

    member_rows: list[tuple[str, dict[str, Any]]] = []          # (member id, row)
    group_rows: list[dict[str, Any]] = []
    corrections: list[dict[str, Any]] = []
    moved: dict[str, list[int]] = defaultdict(lambda: [0, 0])      # liquid code -> [in, out]
    last_day = meeting.date
    for entry, lines in entries:
        last_day = max(last_day, entry_day(entry.created_at))
        for code, d, c in lines:
            if _is_liquid(code):
                moved[code][0] += d
                moved[code][1] += c
        if entry.id in undone_here or entry.reverses_id in here:
            continue                                  # made and undone in this meeting: nothing happened
        if entry.reverses_id:
            corrections.append({"entry": entry, "lines": lines})
            continue
        money = _money_of(entry, lines, labels, details.get(entry.id))
        if entry.member_id:
            member_rows += [(entry.member_id, {**who(entry.member_id), **r})
                            for r in member_entry_rows(entry, lines, money)]
        else:
            group_rows += group_entry_rows(entry, lines, money, details.get(entry.id), labels)

    # Corrections: what each one undoes, and in which meeting that was.
    originals = {e.id: e for e, _ in entries_with_lines(
        session, group.id, ids=[c["entry"].reverses_id for c in corrections])} if corrections else {}
    numbers: dict[str, int] = {}
    correction_rows = []
    for c in corrections:
        entry, lines = c["entry"], c["lines"]
        original = originals.get(entry.reverses_id or "")
        if original is not None and original.meeting_id and original.meeting_id not in numbers:
            numbers[original.meeting_id] = get_meeting(session, original.meeting_id).number
        heads = sorted({code.split(":")[1] if code.startswith("savings:") else code.split(":")[0]
                        for code, _, _ in lines if not _is_liquid(code)})
        correction_rows.append({
            **{k: v for k, v in who(entry.member_id).items() if k == "member_name"},
            "head": ", ".join(label_of(mapping, "transaction_type", h) for h in heads),
            "amount": sum(d for _, d, _ in lines),
            "corrects_meeting": numbers.get(original.meeting_id or "") if original else None,
            "narration": entry.narration or None})

    # Bank and cash box: closing is the books' balance after the meeting's last entry day.
    balances = {a.code: amount for a, amount in account_balances(session, group.id, last_day) if _is_liquid(a.code)}
    by_account: dict[BankLabel, list[int]] = {}
    for code in sorted(set(balances) | set(moved)):
        if not _is_bank(code):
            continue
        label = _bank_label(labels, code)
        row = by_account.setdefault(label, [0, 0, 0])
        row[0] += moved[code][0] if code in moved else 0
        row[1] += moved[code][1] if code in moved else 0
        row[2] += balances.get(code, 0)
    bank_rows = [{"bank_name": label.bank_name, "account": label.account, "received": got, "paid": paid,
                  "closing": closing, "opening": closing - got + paid}
                 for label, (got, paid, closing) in by_account.items() if got or paid or closing]
    cash_in, cash_out = moved[CASH] if CASH in moved else (0, 0)
    cash_closing = balances.get(CASH, 0)
    cash_row = {"opening": cash_closing - cash_in + cash_out, "received": cash_in, "paid": cash_out,
                "closing": cash_closing, "counted": meeting.counted_cash}

    marks = marks_of(session, meeting)
    attendance = []
    for m in _members_on(list(members.values()), marks, meeting.date):
        mark = marks.get(m.id)
        attendance.append({"member_name": m.name_roman, "member_code": m.lokos_code,
                           "attendance": "present" if mark is not None and mark.present else "absent",
                           "reason": (mark.reason or None) if mark is not None else None})
    present = sum(1 for a in attendance if a["attendance"] == "present")

    summary: dict[str, dict[str, Any]] = {}
    columns = {"compulsory_savings": "compulsory_savings", "voluntary_savings": "voluntary_savings",
               "other_receipts": "other_receipts", "saving_withdrawal": "saving_withdrawal",
               "loan_disbursement": "loan_disbursement", "other_payments": "other_payments"}
    for member_id, r in member_rows:
        if r["screen"] == "adjustment":
            continue
        s = summary.setdefault(member_id, {"member_name": r["member_name"], "member_code": r["member_code"]})
        if r["screen"] == "loan_repayment":
            s["loan_repayment_principal"] = s.get("loan_repayment_principal", 0) + r.get("principal", 0)
            s["loan_repayment_interest"] = s.get("loan_repayment_interest", 0) + r.get("interest", 0)
        else:
            key = columns[r["screen"]]
            s[key] = s.get(key, 0) + r["amount"]

    requests = [{**who(r.member_id), "amount": r.amount, "period_months": r.period_months, "category": r.category,
                 "purpose": r.purpose, "valid_until": r.valid_until, "status": r.status}
                for r in requests_in_meeting(session, group.id, meeting.id, meeting.date)]
    disbursed = []
    for loan in loans_of(session, group.id):
        if loan.entry_id not in here or loan.entry_id in undone_here:
            continue
        state = member_loans(session, group.id, loan.member_id, until=last_day).by_id(loan.id)
        schedule = state.schedule
        disbursed.append({**who(loan.member_id), "fund_source": loan.fund_source, "amount": loan.amount,
                          "period_months": schedule.months if schedule else None,
                          "moratorium_months": schedule.moratorium_months if schedule else None,
                          "rate_per_year": percent_text(schedule.rate_num, schedule.rate_den) if schedule else None,
                          "frequency": schedule.frequency if schedule else None,
                          "first_due_on": state.slots[0].due_on if state.slots else None, "mode": loan.paid_from})
    borrowings = [{"institution": b.institution, "lender_name": b.lender_name or None,
                   "account_no": f"XXXX{b.account_last4}" if b.account_last4 else None,
                   "effective_on": b.effective_on, "fund_source": b.fund_source or None, "loan_type": b.loan_type,
                   "disbursed_on": b.disbursed_on, "amount": b.amount, "rate_per_year": bp_text(b.rate_bp_per_year),
                   "period_months": b.period_months, "frequency": b.frequency,
                   "moratorium_months": b.moratorium_months,
                   "credit_limit": b.credit_limit if b.loan_type == "cash_credit" else None,
                   "renewal_on": b.renewal_on}
                  for b in borrowings_of(session, meeting.id) if b.entry_id not in undone_here]

    bank_open = sum(r["opening"] for r in bank_rows)
    bank_close = sum(r["closing"] for r in bank_rows)
    rows = {
        "meeting": [{"group_name": group.name, "group_code": group.lokos_code, "meeting_number": meeting.number,
                     "meeting_date": meeting.date, "meeting_type": meeting.type, "present": present,
                     "absent": len(attendance) - present, "cash_opening": cash_row["opening"],
                     "cash_closing": cash_closing, "bank_opening": bank_open, "bank_closing": bank_close,
                     "sealed": "yes" if meeting.status == SEALED else "no"}],
        "attendance": _numbered(attendance),
        "member_transactions": _numbered([r for _, r in member_rows]),
        "member_summary": _numbered(list(summary.values())),
        "loan_requests": _numbered(requests),
        "loan_disbursements": _numbered(disbursed),
        "group_transactions": _numbered(group_rows),
        "new_borrowings": _numbered(borrowings),
        "bank": bank_rows,
        "cash_box": [cash_row],
        "corrections": _numbered(correction_rows),
    }
    name = f"lokos-meeting-{_safe(group.lokos_code or group.name)}-{meeting.number}-{meeting.date.isoformat()}.xlsx"
    return _book(mapping, "meeting", name, rows, {"group_code": group.lokos_code or "", "group_name": group.name})


# ---- Profiles ----------------------------------------------------------------------------------

def lokos_export_profiles(session: Session, group_id: str) -> Export:
    """`lokos_export_profiles`: the SHG's profile, members, bank accounts and office bearers."""
    from ...identity.roles import office_bearers
    from ...registry.bank_accounts import accounts_of, masked
    from ...registry.bylaws import bylaws_on, history
    from ...registry.locations import chain
    from ...registry.members import members_of
    from ...registry.shg_vo_clf import get_group

    group = get_group(session, group_id)
    mapping = lokos_mapping()
    places = {p.level: f"{p.name} ({p.lgd_code})" for p in chain(session, group.lgd_code)} if group.lgd_code else {}
    parent = get_group(session, group.parent_id) if group.parent_id else None
    rules = bylaws_on(session, group_id, today()).rules if history(session, group_id) else None
    shg = {"name": group.name, "group_code": group.lokos_code, "shg_type": group.shg_type,
           "special_tags": ", ".join(json.loads(group.special_tags or "[]")) or None,
           "formation_date": group.formation_date, "promoted_by": group.promoted_by, "status": group.status,
           "approval_state": group.approval_state, "system_tag": group.system_tag, "address": group.address or None,
           "state": places.get("state"), "district": places.get("district"), "block": places.get("block"),
           "gram_panchayat": places.get("gram_panchayat"), "village": places.get("village"),
           "lgd_code": group.lgd_code, "parent_code": parent.lokos_code if parent else None,
           "version": group.version}
    if rules is not None:
        shg |= {"meeting_frequency": rules.meeting_frequency, "meeting_day": rules.meeting_day or None,
                "compulsory_savings": rules.compulsory_savings, "voluntary_savings": rules.voluntary_savings,
                "savings_interest": rules.savings_interest_percent_per_year}
    members = members_of(session, group_id)
    by_id = {m.id: m for m in members}
    member_rows = [{"member_name": m.name_roman, "member_name_local": m.name_devanagari or None,
                    "member_code": m.lokos_code, "relation_type": m.relation_type or None,
                    "relation_name": m.relation_name or None, "gender": m.gender, "date_of_birth": m.date_of_birth,
                    "age": m.age_years, "kyc_document_type": m.kyc_document_type or None,
                    "kyc_id_type": m.kyc_id_type or None, "insurance_type": m.insurance_type or None,
                    "insurance_valid_until": m.insurance_valid_until, "cadre_category": m.cadre_category or None,
                    "cadre_role": m.cadre_role or None, "joined_on": m.joined_on, "left_on": m.left_on,
                    "status": m.status} for m in members]
    bank_rows = [{"bank_name": a.bank_name, "branch": a.branch, "ifsc": a.ifsc, "account": masked(a.number_last4),
                  "opened_on": a.opened_on, "primary": "yes" if a.is_primary else "no"}
                 for a in accounts_of(session, group_id)]
    bearer_rows = []
    for ob in office_bearers(session, group_id):
        m = by_id.get(ob.member_id or "")
        bearer_rows.append({"designation": ob.role, "member_name": m.name_roman if m else ob.name,
                            "member_code": m.lokos_code if m else None, "signatory": "yes",
                            "since": entry_day(ob.since) if ob.since else None})
    rows = {"shg": [shg], "members": _numbered(member_rows), "bank_accounts": _numbered(bank_rows),
            "office_bearers": _numbered(bearer_rows)}
    name = f"lokos-profiles-{_safe(group.lokos_code or group.name)}-{today().isoformat()}.xlsx"
    return _book(mapping, "profiles", name, rows, {"group_code": group.lokos_code or "", "group_name": group.name})
