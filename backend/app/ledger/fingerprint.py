"""`daily_fingerprint`: one root for the day over every group's seals.

Each seal's payload hash is a leaf; leaves are ordered by when the seal was made, and a Merkle
tree (sha256, with 0x00 before a leaf and 0x01 before a pair, so a leaf can't pass for a node)
gives one root. That root is sent to federations and published: a group can later prove its
seal was in the day's root with `fingerprint_proof`, without showing any other group's data.

It reads seals across groups, so it runs with the system scope (a job, or the route that
publishes it); it keeps only hashes. A day is fingerprinted once it is over, and kept: asking
again recomputes it and says whether it still matches.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import date

from sqlmodel import Session, select

from ..core.errors import api_error, fail
from ..core.time import INDIA_TZ, today as today_in
from .chain import GENESIS
from .dates import after, day_start, entry_day
from .models import DailyFingerprint, Seal


@dataclass(frozen=True)
class Fingerprint:
    day: date
    root: str
    seal_count: int
    matches: bool               # the stored root still equals a fresh computation


@dataclass(frozen=True)
class Proof:
    day: date
    leaf: str                   # the seal's payload hash
    path: list[tuple[str, str]]  # (side the sibling is on: "left" | "right", sibling hash)
    root: str


def _leaf(h: str) -> bytes:
    return hashlib.sha256(b"\x00" + bytes.fromhex(h)).digest()


def _node(left: bytes, right: bytes) -> bytes:
    return hashlib.sha256(b"\x01" + left + right).digest()


def merkle_root(leaves: list[str]) -> str:
    """The root over these hex hashes; an odd node out moves up a level as it is. No leaves: GENESIS."""
    if not leaves:
        return GENESIS
    level = [_leaf(h) for h in leaves]
    while len(level) > 1:
        level = [_node(level[i], level[i + 1]) if i + 1 < len(level) else level[i] for i in range(0, len(level), 2)]
    return level[0].hex()


def merkle_path(leaves: list[str], index: int) -> list[tuple[str, str]]:
    level, path = [_leaf(h) for h in leaves], []
    while len(level) > 1:
        sibling = index ^ 1
        if sibling < len(level):
            path.append(("right" if sibling > index else "left", level[sibling].hex()))
        level = [_node(level[i], level[i + 1]) if i + 1 < len(level) else level[i] for i in range(0, len(level), 2)]
        index //= 2
    return path


def verify_proof(leaf: str, path: list[tuple[str, str]], root: str) -> bool:
    node = _leaf(leaf)
    for side, sibling in path:
        node = _node(bytes.fromhex(sibling), node) if side == "left" else _node(node, bytes.fromhex(sibling))
    return node.hex() == root


def seal_leaves(session: Session, day: date, tz: str = INDIA_TZ) -> list[tuple[str, str]]:
    """(seal id, payload hash) of every seal made on this India date, in the order they were made."""
    rows = session.exec(select(Seal).where(Seal.created_at >= day_start(day, tz), Seal.created_at < after(day, tz))
                        .order_by(Seal.created_at, Seal.id)).all()
    return [(s.id, s.payload_hash) for s in rows]


def daily_fingerprint(session: Session, day: date, *, today: date | None = None,
                      tz: str = INDIA_TZ) -> Fingerprint:
    """`daily_fingerprint`: the day's root, stored the first time it is asked for. Run it with the
    system scope: a narrower scope would leave other groups' seals out."""
    if day >= (today or today_in(tz)):
        fail("day_not_over", "ledger_day_not_over", 409)
    leaves = [h for _, h in seal_leaves(session, day, tz)]
    root = merkle_root(leaves)
    stored = session.exec(select(DailyFingerprint).where(DailyFingerprint.day == day)).first()
    if stored is None:
        session.add(DailyFingerprint(day=day, root=root, seal_count=len(leaves), leaves=json.dumps(leaves)))
        session.flush()
        return Fingerprint(day, root, len(leaves), True)
    return Fingerprint(day, stored.root, stored.seal_count, stored.root == root and json.loads(stored.leaves) == leaves)


def fingerprint_proof(session: Session, seal: Seal, tz: str = INDIA_TZ) -> Proof:
    """The path from one seal to its day's stored root: a group shows only this, never other groups'."""
    day = entry_day(seal.created_at, tz)
    stored = session.exec(select(DailyFingerprint).where(DailyFingerprint.day == day)).first()
    if stored is None:
        raise api_error("no_fingerprint", "ledger_no_fingerprint", 404)
    leaves = json.loads(stored.leaves)
    if seal.payload_hash not in leaves:
        fail("not_in_fingerprint", "ledger_not_in_fingerprint", 409)
    return Proof(day, seal.payload_hash, merkle_path(leaves, leaves.index(seal.payload_hash)), stored.root)
