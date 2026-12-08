"""Stable bytes for hashing and signing, and the hash itself.

The phone and the server must produce identical bytes for the same object, so the form is
fixed: keys sorted, UTF-8 (no \\u escapes), no spaces. Floats are refused, because two
languages can print the same float differently; money is int and anything else that gets
signed is text, int, bool, null, a list or an object.
"""

from __future__ import annotations

import hashlib
import json


def _check(value: object, path: str = "$") -> None:
    if isinstance(value, float):
        raise TypeError(f"floats cannot be hashed reliably ({path} = {value!r}); use int or text")
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise TypeError(f"object keys must be text ({path} has {key!r})")
            _check(item, f"{path}.{key}")
    elif isinstance(value, (list, tuple)):
        for i, item in enumerate(value):
            _check(item, f"{path}[{i}]")
    elif not (value is None or isinstance(value, (str, int, bool))):
        raise TypeError(f"cannot hash {type(value).__name__} at {path}")


def canonical_json(value: object) -> bytes:
    """The canonical bytes of a JSON-shaped value."""
    _check(value)
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def sha256_hex(data: bytes) -> str:
    """SHA-256 of some bytes, as 64 lower-case hex characters."""
    return hashlib.sha256(data).hexdigest()
