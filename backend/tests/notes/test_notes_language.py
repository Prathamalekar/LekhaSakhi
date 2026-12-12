"""`notes_in_language`: the notes' items read back in her language (Sarvam translates and
transliterates them), the stored notes untouched; Hindi needs no translator, and a failure is said in
Hindi."""

from __future__ import annotations

from app.core.phrases import Line
from app.core.settings import Settings
from app.notes import language
from app.routes.notes import get_notes_translator
from app.voice.providers.base import ProviderError

from .conftest import FakeModel, golden, start_meeting
from .test_notes_engine import _draft


class FakeSarvam:
    def __init__(self, fail: bool = False):
        self.fail, self.calls = fail, []

    def translate(self, text, source, target):
        self.calls.append(("translate", source, target))
        if self.fail:
            raise ProviderError("sarvam", "timeout", "slow")
        return f"मराठी {text}"

    def transliterate(self, text, source, target="en-IN"):
        self.calls.append(("transliterate", source, target))
        return f"MR {text}"


def test_a_text_is_translated_once_and_kept_and_a_failure_stays_hindi():
    language.forget()
    fake = FakeSarvam()
    tr = language.translator(fake, "mr")
    assert tr("हैंडपंप खराब है") == Line("मराठी हैंडपंप खराब है", "MR मराठी हैंडपंप खराब है")
    tr("हैंडपंप   खराब है")                                     # the same words: kept, not asked again
    assert fake.calls == [("translate", "hi-IN", "mr-IN"), ("transliterate", "mr-IN", "en-IN")]
    language.forget()
    assert language.translator(FakeSarvam(fail=True), "mr")("पानी नहीं है") == Line("पानी नहीं है", "पानी नहीं है")


def test_hindi_or_no_sarvam_needs_no_translator():
    assert language.for_language(Settings(sarvam_api_key="k"), "hi") is None
    assert language.for_language(Settings(), "mr") is None
    assert language.for_language(Settings(sarvam_api_key="k"), "mr") is not None


def test_the_readback_says_the_items_in_her_language_and_the_notes_stay_hindi(app_with):
    language.forget()
    g = golden("goat_loan")
    client = app_with(FakeModel([g["gemini_reply"]]))
    meeting_id = start_meeting(client, g["utterances"])
    _draft(client, meeting_id)
    hindi = client.get(f"/api/meetings/{meeting_id}/notes/readback").json()

    client.app.dependency_overrides[get_notes_translator] = lambda: language.translator(FakeSarvam(), "mr")
    marathi = client.get(f"/api/meetings/{meeting_id}/notes/readback", headers={"X-Language": "mr"}).json()
    issues = next(s for s in marathi["sections"] if s["key"] == "issues")
    assert all(i["speak"].startswith("मराठी ") and i["show"].startswith("MR ") for i in issues["items"])
    hindi_issues = next(s for s in hindi["sections"] if s["key"] == "issues")
    assert [i["speak"] for i in hindi_issues["items"]] == [i["speak"].removeprefix("मराठी ") for i in issues["items"]]
    stored = client.get(f"/api/meetings/{meeting_id}/notes").json()
    assert "मराठी" not in str(stored)                              # the notes (and their seal hash) never change
