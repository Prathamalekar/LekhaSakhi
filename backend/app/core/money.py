"""Money is whole rupees as int, everywhere. No floats in the money path."""

from __future__ import annotations

from sqlalchemy import Integer
from sqlalchemy.types import TypeDecorator


def rupees(value: object, what: str = "amount", limit: int | None = None) -> int:
    """Accept only whole, non-negative rupees as int, and at most `limit` when one is given.

    A float, a bool, a string or a negative amount raises, so ₹100.5 can never get in.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{what} must be whole rupees as int, got {value!r}")
    if value < 0:
        raise ValueError(f"{what} cannot be negative: {value}")
    if limit is not None and value > limit:
        raise ValueError(f"{what} is above the limit of {limit}: {value}")
    return value


class WholeRupees(TypeDecorator):
    """An INTEGER money column that refuses anything but whole, non-negative rupees.

    PostgreSQL would quietly round 100.5 to 101 when it is written into an INTEGER column, so
    every money value is checked with `rupees` before it is sent. The column's CHECK (>= 0) in
    the migration still guards against negative amounts written any other way.
    """

    impl = Integer
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value is None else rupees(value)
