"""The phone's copy of the lexicon and phrases, and the fixtures its parser and read-back are
checked against, match what the server's code makes now (docs/ANDROID_APP.md, A3)."""

import pytest

from app.voice.parse.normalize import PARSER_LANGUAGES
from app.voice.phone_fixtures import render


@pytest.mark.parametrize("lang", PARSER_LANGUAGES)
def test_the_phone_files_are_up_to_date(lang):
    stale = [str(path) for path, text in render(lang).items()
             if not path.exists() or path.read_text(encoding="utf-8") != text]
    assert not stale, f"out of date: {stale}; run 'python -m app.voice.phone_fixtures' and commit them"
