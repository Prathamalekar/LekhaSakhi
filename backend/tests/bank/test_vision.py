"""Google Cloud Vision as the prototype's passbook reader (bank.vision), with a fake Google."""

import json
from datetime import date

import httpx
import pytest

from app.bank.passbook_scan import parse_passbook_text, read_photo
from app.bank.vision import lines_from_words, read_with_vision
from app.core.errors import ApiError
from app.core.settings import Settings
from app.voice.providers.base import ProviderError


def box(text: str, left: int, top: int, width: int = 60, height: int = 20) -> dict:
    return {"description": text, "boundingPoly": {"vertices": [
        {"x": left, "y": top}, {"x": left + width, "y": top},
        {"x": left + width, "y": top + height}, {"x": left, "y": top + height}]}}


# Two passbook rows, in the column order Vision tends to give (dates first, then the amounts).
WORDS = [
    box("01/04/2026", 10, 100), box("02/04/2026", 10, 140),
    box("BY", 120, 101), box("CASH", 160, 99), box("TO", 120, 141), box("ATM", 160, 139),
    box("5,000.00", 300, 102), box("1,000.00", 300, 142),
    box("12,500.00", 420, 100), box("11,500.00", 420, 140),
]


def test_words_become_passbook_lines_read_left_to_right():
    assert lines_from_words(WORDS).splitlines() == [
        "01/04/2026 BY CASH 5,000.00 12,500.00",
        "02/04/2026 TO ATM 1,000.00 11,500.00",
    ]


def test_the_rebuilt_lines_parse_into_rows_with_direction():
    rows = parse_passbook_text(lines_from_words(WORDS))
    assert [(r.value_date, r.direction, r.amount, r.balance) for r in rows] == [
        (date(2026, 4, 1), "in", 5000, 12500), (date(2026, 4, 2), "out", 1000, 11500)]


def fake_google(answer: dict, status: int = 200, seen: list | None = None) -> httpx.MockTransport:
    def handle(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        return httpx.Response(status, json=answer)
    return httpx.MockTransport(handle)


def test_vision_is_asked_for_document_text_with_the_key_in_a_header():
    seen: list[httpx.Request] = []
    page = {"responses": [{"textAnnotations": [{"description": "whole page"}, *WORDS]}]}
    text = read_with_vision("k-123", b"\xff\xd8photo", timeout=5, transport=fake_google(page, seen=seen))
    assert text.startswith("01/04/2026 BY CASH")
    sent = json.loads(seen[0].content)
    assert seen[0].headers["X-Goog-Api-Key"] == "k-123" and "k-123" not in str(seen[0].url)
    assert sent["requests"][0]["features"] == [{"type": "DOCUMENT_TEXT_DETECTION"}]


def test_a_photo_with_no_text_is_empty_and_a_refusal_is_a_provider_error():
    assert read_with_vision("k", b"x", timeout=5, transport=fake_google({"responses": [{}]})) == ""
    with pytest.raises(ProviderError) as refused:
        read_with_vision("secret-xyz", b"x", timeout=5, transport=fake_google({"error": {}}, status=403))
    assert refused.value.kind == "rejected" and "secret-xyz" not in str(refused.value)
    with pytest.raises(ProviderError):
        read_with_vision("k", b"x", timeout=5, transport=fake_google({"responses": [{"error": {"code": 3}}]}))


def test_read_photo_uses_vision_only_without_our_own_ocr_server():
    page = {"responses": [{"textAnnotations": [{"description": "all"}, *WORDS]}]}
    with_vision = Settings(google_vision_api_key="k")
    assert "12,500.00" in read_photo(with_vision, b"img", "image/jpeg", transport=fake_google(page))
    with pytest.raises(ApiError) as nothing:
        read_photo(Settings(), b"img", "image/jpeg")
    assert nothing.value.status == 503
    with pytest.raises(ApiError) as failed:
        read_photo(with_vision, b"img", "image/jpeg", transport=fake_google({}, status=500))
    assert failed.value.status == 502
