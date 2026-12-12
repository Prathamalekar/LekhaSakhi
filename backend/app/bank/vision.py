"""Google Cloud Vision, the prototype's passbook reader (docs/PROTOTYPE_PLAN.md): a photo becomes
text, one passbook line per line, for `passbook_scan.parse_passbook_text`.

It is used only when our own OCR server (OCR_SERVER_URL) is not set. Vision copies the characters
it sees; it never decides an amount. Every row is still read back to her and counts only after her
"haan".

Vision's own full text runs down a table's columns (all the dates, then all the amounts), which
would break a line-by-line parser. So the lines are rebuilt from each word's position: words
whose middles sit at the same height are one line, read left to right.

    POST https://vision.googleapis.com/v1/images:annotate   header X-Goog-Api-Key
    {"requests": [{"image": {"content": <base64>}, "features": [{"type": "DOCUMENT_TEXT_DETECTION"}],
                   "imageContext": {"languageHints": ["hi", "en"]}}]}
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
from statistics import median

import httpx

from ..voice.providers.base import ProviderError, call, client, json_of

NAME = "google_vision"
URL = "https://vision.googleapis.com/v1/images:annotate"


@dataclass(frozen=True)
class Word:
    text: str
    left: float
    middle: float        # the word's vertical middle
    height: float


def _word(annotation: dict) -> Word | None:
    points = (annotation.get("boundingPoly") or {}).get("vertices") or []
    text = str(annotation.get("description") or "").strip()
    if not text or len(points) < 3:
        return None
    xs = [float(p.get("x", 0)) for p in points]
    ys = [float(p.get("y", 0)) for p in points]
    top, bottom = min(ys), max(ys)
    return Word(text, min(xs), (top + bottom) / 2, max(bottom - top, 1.0))


def lines_from_words(annotations: list[dict]) -> str:
    """Vision's word boxes (textAnnotations without its first, whole-page entry) as lines of text."""
    words = [w for w in (_word(a) for a in annotations) if w is not None]
    if not words:
        return ""
    tolerance = median(w.height for w in words) * 0.6
    lines: list[list[Word]] = []
    for word in sorted(words, key=lambda w: w.middle):
        if lines and abs(word.middle - median(w.middle for w in lines[-1])) <= tolerance:
            lines[-1].append(word)
        else:
            lines.append([word])
    return "\n".join(" ".join(w.text for w in sorted(line, key=lambda w: w.left)) for line in lines)


def read_with_vision(api_key: str, image: bytes, *, timeout: float,
                     transport: httpx.BaseTransport | None = None) -> str:
    """The photo's text, line by line. Raises ProviderError (never with the key or the photo)."""
    body = {"requests": [{
        "image": {"content": base64.b64encode(image).decode("ascii")},
        "features": [{"type": "DOCUMENT_TEXT_DETECTION"}],
        "imageContext": {"languageHints": ["hi", "en"]},
    }]}
    with client(timeout, transport) as http:
        response = call(NAME, lambda: http.post(URL, json=body, headers={"X-Goog-Api-Key": api_key}))
    answers = json_of(NAME, response).get("responses")
    if not isinstance(answers, list) or not answers or not isinstance(answers[0], dict):
        raise ProviderError(NAME, "invalid", f"{NAME}: unexpected answer")
    answer = answers[0]
    if answer.get("error"):
        raise ProviderError(NAME, "invalid", f"{NAME}: could not read the photo")
    annotations = answer.get("textAnnotations")
    if not isinstance(annotations, list):
        return ""                                   # a photo with no text on it
    return lines_from_words([a for a in annotations[1:] if isinstance(a, dict)])
