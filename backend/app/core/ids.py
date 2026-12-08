"""Record ids: ULIDs (https://github.com/ulid/spec).

A ULID is 128 bits: a 48-bit millisecond timestamp, then 80 random bits, written as 26
characters of Crockford base32. Phones can make them offline without asking the server,
and they sort by creation time.

Ids from this process are also strictly increasing: two ids made in the same millisecond
share the timestamp and the second one's random part is the first one's plus one. So
ORDER BY id keeps insertion order, as integer ids did.
"""

from __future__ import annotations

import re
import secrets
import threading
import time

ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"   # Crockford base32: no I, L, O or U
ID_LENGTH = 26
_ID_PATTERN = re.compile(rf"^[0-7][{ALPHABET}]{{25}}$")
_RANDOM_BITS = 80
_MAX_RANDOM = (1 << _RANDOM_BITS) - 1

_lock = threading.Lock()
_last_ms = -1
_last_random = 0


def _encode(value: int) -> str:
    return "".join(ALPHABET[(value >> shift) & 31] for shift in range(125, -1, -5))


def new_id() -> str:
    """A new ULID, greater than every id this process made before."""
    global _last_ms, _last_random
    with _lock:
        ms = time.time_ns() // 1_000_000
        if ms > _last_ms:
            random_part = secrets.randbits(_RANDOM_BITS)
        else:                                   # same millisecond, or the clock went back
            ms, random_part = _last_ms, _last_random + 1
            if random_part > _MAX_RANDOM:       # 2^80 ids in one millisecond: borrow the next one
                ms, random_part = ms + 1, secrets.randbits(_RANDOM_BITS)
        _last_ms, _last_random = ms, random_part
    return _encode((ms << _RANDOM_BITS) | random_part)


def is_id(value: object) -> bool:
    """True for a well-formed ULID in canonical (upper-case) form."""
    return isinstance(value, str) and bool(_ID_PATTERN.match(value))


def id_time_ms(value: str) -> int:
    """The millisecond timestamp inside an id."""
    if not is_id(value):
        raise ValueError(f"not an id: {value!r}")
    number = 0
    for char in value:
        number = number * 32 + ALPHABET.index(char)
    return number >> _RANDOM_BITS
