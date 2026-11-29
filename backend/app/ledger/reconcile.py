"""The closing cash check: expected cash vs what the treasurer counted."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .engine import CONFIRMED, CORRECTED, Entry, rupees


@dataclass(frozen=True)
class CashCheck:
    expected: int
    counted: int
    difference: int              # expected - counted: positive = cash short, negative = extra cash
    matches: bool
    recheck_member_ids: list[int]  # members with corrections turn yellow when cash differs


def expected_cash(entries: Iterable[Entry]) -> int:
    """Sum of confirmed savings, interest, principal and fines. Pending rows never count."""
    return sum(e.amount for e in entries if e.status == CONFIRMED)


def check_cash(entries: Iterable[Entry], counted: int) -> CashCheck:
    entries = list(entries)
    rupees(counted, "counted cash")
    expected = expected_cash(entries)
    difference = expected - counted
    recheck: list[int] = []
    if difference:
        recheck = sorted({e.member_id for e in entries
                          if e.status == CORRECTED and e.member_id is not None})
    return CashCheck(expected, counted, difference, difference == 0, recheck)
