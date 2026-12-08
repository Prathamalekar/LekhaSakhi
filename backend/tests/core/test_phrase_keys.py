"""Every phrase key the code names exists, so no refusal can crash while being spoken."""

import re
from pathlib import Path

from app.core.phrases import phrases

APP = Path(__file__).resolve().parents[2] / "app"
# fail("code", "phrase_key", ...) and say("phrase_key", ...), with a literal key
CALLS = re.compile(r"""\b(?:fail\(\s*"[a-z_]+"\s*,\s*|say\(\s*)"([a-z0-9_]+)\"""")


def test_every_named_phrase_exists():
    known = phrases()
    used = {(path.relative_to(APP).as_posix(), key)
            for path in APP.rglob("*.py") for key in CALLS.findall(path.read_text(encoding="utf-8"))}
    assert used, "the pattern found no calls"
    assert sorted((where, key) for where, key in used if key not in known) == []
