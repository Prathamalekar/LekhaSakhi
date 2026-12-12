"""The voice quality check (spec): a fixture corpus per language, scored per category, and the
read-back must start within 1.5 seconds.

ACCURACY_BAR is ours until the group agrees one: every category must reach it on its own. The
corpus is tests/fixtures/voice/<lang>/corpus.json; a new language adds its own file and passes
this same test. Noisy audio is not in it yet: that needs recordings, and the server keeps none.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.settings import Settings
from app.main import create_app
from app.voice.parse.amounts import parse_amounts
from app.voice.parse.classify import IntentContext, classify_intent
from app.voice.parse.names import Person, match_member
from app.voice.parse.numbers import parse_number
from tests.helpers import member_ids, start_meeting

ACCURACY_BAR = 0.95
READ_BACK_SECONDS = 1.5
ROOT = Path(__file__).resolve().parents[2]
CORPORA = sorted((ROOT / "tests" / "fixtures" / "voice").glob("*/corpus.json"))
SEED = json.loads((ROOT / "seed" / "jai_maa_durga_shg.json").read_text(encoding="utf-8"))
DIRECTORY = [Person(m["name_roman"], m["name_roman"], m["name_devanagari"], tuple(m.get("aliases", ())))
             for m in SEED["members"]]


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _amounts_right(text, kind, amounts) -> bool:
    r = parse_amounts(text)
    return r.kind == kind and (kind != "clear" or r.amounts() == amounts)


def _name_right(text, expected) -> bool:
    m = match_member(text, DIRECTORY)
    return (m.member.name_roman if m.member else None) == expected


CHECKS = {
    "numbers": lambda text, value: parse_number(text) == value,
    "fractions": lambda text, value: parse_number(text) == value,
    "amounts": _amounts_right,
    "names": _name_right,
    "intents": lambda text, waiting, intent: classify_intent(text, IntentContext(waiting)) == intent,
}


@pytest.mark.parametrize("path", CORPORA, ids=lambda p: p.parent.name)
@pytest.mark.parametrize("category", CHECKS)
def test_each_category_meets_the_bar(path, category):
    items = _load(path)[category]
    assert len(items) >= 15, f"{category}: too few examples to measure"
    wrong = [item for item in items if not CHECKS[category](*item)]
    accuracy = 1 - len(wrong) / len(items)
    assert accuracy >= ACCURACY_BAR, f"{category}: {accuracy:.0%} < {ACCURACY_BAR:.0%}; wrong: {wrong}"


def test_read_back_starts_within_one_and_a_half_seconds(fresh_db):
    """From her words arriving to the read-back line being ready, through the real API."""
    with TestClient(create_app(Settings(database_url=fresh_db, dev_sign_in=True, seed_on_start=True))) as client:
        meeting, ids = start_meeting(client), member_ids(client)
        slowest = 0.0
        for text, kind, _ in _load(CORPORA[0])["amounts"]:
            started = time.perf_counter()
            r = client.post("/api/understand", json={"meeting_id": meeting["id"], "member_id": ids["Meena"],
                                                     "expect": "amounts", "alternatives": [{"text": text}]})
            slowest = max(slowest, time.perf_counter() - started)
            assert r.status_code == 200 and r.json()["line"], (text, r.text)
        assert slowest < READ_BACK_SECONDS, f"slowest read-back took {slowest:.2f}s"
