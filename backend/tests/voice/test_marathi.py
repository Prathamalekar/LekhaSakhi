"""Her language (step 10): Marathi number words, every line in the language the phone asks for, a line
not yet translated said whole in Hindi, and the translation command keeping each {placeholder}."""

from __future__ import annotations

import json
import shutil

import pytest
from fastapi.testclient import TestClient

from app.core import language, phrases as phrase_mod
from app.core.language import speaking
from app.core.phrases import Line, say
from app.core.settings import Settings
from app.main import create_app
from app.voice import language_pack as pack_mod
from app.voice.readback import _to_words, date_line, to_words
from app.voice.providers.base import ProviderError
from app.voice.translate import shield, translate_all, unshield


def _clear() -> None:
    phrase_mod.phrases.cache_clear()
    language.spoken_languages.cache_clear()
    pack_mod.language_pack.cache_clear()


@pytest.fixture
def packs(tmp_path, monkeypatch):
    """The real packs, with no Marathi phrases (whatever the translation has written so far)."""
    real = phrase_mod.LANG_DIR
    shutil.copytree(real / "hi", tmp_path / "hi")
    shutil.copytree(real / "mr", tmp_path / "mr")
    (tmp_path / "mr" / "phrases.json").unlink(missing_ok=True)
    monkeypatch.setattr(phrase_mod, "LANG_DIR", tmp_path)
    _clear()
    yield tmp_path
    _clear()


@pytest.fixture
def marathi(packs):
    """The real packs, plus a Marathi phrase file with two lines."""
    tmp_path = packs
    (tmp_path / "mr" / "phrases.json").write_text(json.dumps({
        "_machine": {"checked_by": ""},
        "rb_question": {"speak": "बरोबर आहे का?", "show": "Barobar aahe ka?"},
        "rb_savings": {"speak": "बचत {amount} रुपये", "show": "Bachat {amount}"},
    }, ensure_ascii=False), encoding="utf-8")
    _clear()
    return tmp_path


def test_marathi_numbers_join_the_hundreds_and_say_a_plain_hundred_as_shambhar():
    words = {n: _to_words(n, "dev", "mr") for n in (100, 101, 150, 200, 2500, 4550, 125000)}
    assert words == {100: "शंभर", 101: "एकशे एक", 150: "एकशे पन्नास", 200: "दोनशे", 2500: "दोन हजार पाचशे",
                     4550: "चार हजार पाचशे पन्नास", 125000: "एक लाख पंचवीस हजार"}
    assert _to_words(250, "roman", "mr") == "donshe pannaas"
    assert to_words(4550) == "चार हज़ार पाँच सौ पचास"            # Hindi stays as it was


def test_without_its_phrases_marathi_is_not_offered_and_a_request_for_it_gets_hindi(packs):
    assert language.spoken_languages() == ("hi",)
    assert language.chosen("mr") == "hi"


def test_a_line_is_said_in_her_language_and_an_untranslated_one_whole_in_hindi(marathi):
    assert language.spoken_languages() == ("hi", "mr")
    with speaking("mr"):
        assert say("rb_savings", amount=250) == Line("बचत दोनशे पन्नास रुपये", "Bachat ₹250")
        assert say("rb_question").speak == "बरोबर आहे का?"
        fine = say("rb_fine", amount=250)                       # not translated: Hindi, numbers too
        assert "दो सौ पचास" in fine.speak
        assert date_line("2026-12-08").speak == "आठ डिसेंबर"
    assert say("rb_savings", amount=250).speak.startswith("बचत दो सौ पचास")


def test_the_phone_chooses_the_language_with_a_header(marathi, fresh_db):
    app = create_app(Settings(database_url=fresh_db, dev_sign_in=True, seed_on_start=False))

    @app.get("/said")
    def said() -> dict:
        return {"speak": say("rb_savings", amount=100).speak}

    app.router.routes.insert(0, app.router.routes.pop())     # before the screens' catch-all

    with TestClient(app) as c:
        hi = c.get("/said").json()["speak"]
        mr = c.get("/said", headers={"X-Language": "mr"}).json()["speak"]
        odd = c.get("/said", headers={"X-Language": "xx"}).json()["speak"]
        allowed = c.options("/said", headers={"Origin": "https://localhost", "Access-Control-Request-Method": "GET",
                                              "Access-Control-Request-Headers": "x-language"})
    assert (hi, mr, odd) == ("बचत सौ रुपये", "बचत शंभर रुपये", "बचत सौ रुपये")
    assert "x-language" in allowed.headers.get("access-control-allow-headers", "").lower()


class FakeSarvam:
    """Translates by a table; loses the token of one line, as a real model sometimes does."""

    def translate(self, text, source, target):
        assert (source, target) == ("hi-IN", "mr-IN")
        return text.replace("सही है?", "बरोबर आहे का?").replace("X0X जी", "X0X ताई") \
            if "रुपये" not in text else text.replace("X0X", "")

    def transliterate(self, text, source, target="en-IN"):
        return text.replace("बरोबर आहे का?", "Barobar aahe ka?").replace("ताई", "tai")


def test_placeholders_are_shielded_and_a_line_that_loses_one_stays_in_hindi(monkeypatch):
    assert shield("{name} जी, {amount}") == ("X0X जी, X1X", ["name", "amount"])
    assert unshield("X1X आणि X0X", ["name", "amount"]) == "{amount} आणि {name}"
    assert unshield("X0X X0X", ["name"]) is None and unshield("काही नाही", ["name"]) is None
    table = {"rb_question": {"speak": "सही है?", "show": "Sahi hai?"},
             "rb_name": {"speak": "{name} जी", "show": "{name} ji"},
             "rb_savings": {"speak": "बचत {amount} रुपये", "show": "Bachat {amount}"}}
    monkeypatch.setattr("app.voice.translate.phrases", lambda lang="hi": table)
    lines, skipped = translate_all(FakeSarvam(), "mr", {"rb_question": {"speak": "kept", "show": "kept"}})
    assert lines["rb_question"]["speak"] == "kept"                          # already there: not sent again
    assert lines["rb_name"] == {"speak": "{name} ताई", "show": "{name} tai"}
    assert skipped == ["rb_savings"]


class RefusingSarvam(FakeSarvam):
    """Refuses one line (400), as Sarvam does with text it cannot take."""

    def translate(self, text, source, target):
        if "मना" in text:
            raise ProviderError("sarvam", "invalid", "sarvam: refused the request (400)")
        assert text.strip(), "an empty line must never be sent"
        return super().translate(text, source, target)


def test_an_empty_line_is_copied_and_a_refused_line_stays_in_hindi_without_stopping_the_run(monkeypatch):
    table = {"empty": {"speak": "", "show": ""}, "slot": {"speak": "{amount}", "show": "{amount}"},
             "refused": {"speak": "मना", "show": "mana"}, "rb_name": {"speak": "{name} जी", "show": "{name} ji"}}
    monkeypatch.setattr("app.voice.translate.phrases", lambda lang="hi": table)
    lines, skipped = translate_all(RefusingSarvam(), "mr", {})
    assert lines["empty"] == {"speak": "", "show": ""} and lines["slot"] == table["slot"]
    assert lines["rb_name"] == {"speak": "{name} ताई", "show": "{name} tai"}
    assert skipped == ["refused"] and "refused" not in lines
