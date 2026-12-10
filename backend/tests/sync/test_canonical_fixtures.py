"""The phone and the server must make the same bytes and hashes. frontend/src/offline/canonical.fixtures.json
holds cases the app's canonical.test.ts checks too; this side checks them against core.hashing."""

import json
from pathlib import Path

import pytest

from app.core.hashing import canonical_json, sha256_hex

FIXTURES = Path(__file__).resolve().parents[3] / "frontend" / "src" / "offline" / "canonical.fixtures.json"
CASES = json.loads(FIXTURES.read_text(encoding="utf-8"))["cases"]


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_the_server_makes_the_fixture_bytes_and_hash(case):
    assert canonical_json(case["value"]).decode("utf-8") == case["canonical"]
    assert sha256_hex(canonical_json(case["value"])) == case["sha256"]


def test_floats_are_refused_on_this_side_too():
    with pytest.raises(TypeError):
        canonical_json({"confidence": 0.87})


def test_the_server_makes_the_fixture_offline_challenges():
    from app.identity.passkeys import offline_challenge

    for case in json.loads(FIXTURES.read_text(encoding="utf-8"))["offline_challenges"]:
        assert offline_challenge(case["subject_hash"], case["nonce"], case["issued_at"]).hex() == case["challenge"]
