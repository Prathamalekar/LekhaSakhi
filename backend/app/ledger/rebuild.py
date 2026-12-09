"""`rebuild_positions`: recompute everything from the postings, a second way, and compare.

Balances are normally summed by the database (ledger.positions). This replays every entry of the
group in chain order in Python instead, line by line, and checks that both ways agree on every
account and every member's position, that each entry balanced, and that the trial balance does
too. Audits and tests use it to prove that no derived balance drifted.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from sqlmodel import Session

from .accounts import accounts_by_code
from .chain import entries_with_lines
from .models import DEBIT_NORMAL
from .positions import Position, account_balances, positions, trial_balance


@dataclass(frozen=True)
class Rebuilt:
    entries: int
    accounts: dict[str, int]                         # code -> balance, replayed
    positions: dict[str, Position]                   # member -> position, replayed
    differences: list[tuple[str, int, int]] = field(default_factory=list)   # (what, replayed, from the database)
    unbalanced: list[int] = field(default_factory=list)                     # entry numbers that don't balance
    trial_balance_ok: bool = True

    @property
    def matches(self) -> bool:
        return not self.differences and not self.unbalanced and self.trial_balance_ok


def rebuild_positions(session: Session, group_id: str) -> Rebuilt:
    """`rebuild_positions`: every balance replayed from the postings, and every difference found."""
    accounts = accounts_by_code(session, group_id)
    debit: dict[str, int] = defaultdict(int)
    credit: dict[str, int] = defaultdict(int)
    unbalanced, count = [], 0
    for entry, lines in entries_with_lines(session, group_id):
        count += 1
        if sum(d for _, d, _ in lines) != sum(c for _, _, c in lines):
            unbalanced.append(entry.seq)
        for code, d, c in lines:
            debit[code] += d
            credit[code] += c
    replayed = {code: (debit[code] - credit[code] if a.kind in DEBIT_NORMAL else credit[code] - debit[code])
                for code, a in accounts.items()}

    savings: dict[str, dict[str, int]] = defaultdict(dict)
    loans: dict[str, int] = {}
    dividends: dict[str, int] = {}
    for code, a in accounts.items():
        if a.member_id is None:
            continue
        savings[a.member_id]
        if a.head == "savings" and (replayed[code] or a.savings_type == "compulsory"):
            savings[a.member_id][a.savings_type or "compulsory"] = replayed[code]
        elif a.head == "loan":
            loans[a.member_id] = replayed[code]
        elif a.head == "dividend_payable":
            dividends[a.member_id] = replayed[code]
    rebuilt = {m: Position(savings[m], loans.get(m, 0), dividends.get(m, 0)) for m in savings}

    differences = [(code, replayed[code], amount) for account, amount in account_balances(session, group_id)
                   if replayed.get((code := account.code)) != amount]
    stored = positions(session, group_id)
    for m in sorted(set(stored) | set(rebuilt)):
        if stored.get(m, Position()) != rebuilt.get(m, Position()):
            differences.append((f"position:{m}", rebuilt.get(m, Position()).savings_total,
                                stored.get(m, Position()).savings_total))
    tb = trial_balance(session, group_id)
    return Rebuilt(count, replayed, rebuilt, differences, unbalanced, tb.balanced)
