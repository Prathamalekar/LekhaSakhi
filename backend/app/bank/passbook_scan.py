"""`scan_passbook`: a photo of a passbook page becomes candidate rows, each read back before use.

Reading the photo is our own OCR server's job (Tesseract with Hindi data, or PaddleOCR, both
Apache 2.0, run on our servers in India), behind one small contract. Until it runs, the prototype
uses Google Cloud Vision (`bank.vision`, GOOGLE_VISION_API_KEY; docs/PROTOTYPE_PLAN.md):

    POST <OCR_SERVER_URL>/ocr   multipart: file (the photo), languages (hin+eng)
    200 {"text": "01/04/2026 BY CASH 5,000.00 12,500.00\\n..."}

With neither set, the photo is "not running"; text the phone already read (its own OCR) is
parsed the same way. The parser here finds, line by line, a date, the amount and the running
balance. Whether money came in or went out is worked out from the balance before and after,
else from the words on the line (BY, CR, जमा: in; TO, DR, निकासी: out); if neither says, she is
asked. Paise are rounded half up to whole rupees, and the row says so.

Nothing here touches the books: a row she confirms becomes an `open` statement row that
`reconcile` matches against them.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

import httpx
from sqlmodel import Session

from ..core.errors import api_error, fail
from ..core.phrases import Line, say
from ..core.settings import Settings
from ..registry.models import BankAccount
from ..voice.providers.base import ProviderError, call, client, json_of
from .models import BankStatementLine

NAME = "ocr"
MAX_IMAGE_BYTES = 8 * 1024 * 1024
MAX_TEXT_CHARS = 100_000
IMAGE_TYPES = ("image/jpeg", "image/png", "image/webp")
CANDIDATE, OPEN, DISCARDED = "candidate", "open", "discarded"
HELD = "held"             # a bank row a UPI request claimed, waiting for her "haan" (bank.upi)
_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_MONTHS = {m: i for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct",
                                       "nov", "dec"), start=1)}
_DATE = re.compile(r"(?<!\d)(?:(\d{4})-(\d{1,2})-(\d{1,2})"
                   r"|(\d{1,2})[/.\-\s]([A-Za-z]{3}|\d{1,2})[/.\-\s](\d{4}|\d{2}))(?!\d)")
_MONEY = re.compile(r"(?<![\d.,/:-])(\d{1,3}(?:,\d{2,3})+|\d+)(?:\.(\d{1,2}))?(?![\d/:-])")
_CHEQUE = re.compile(r"\b(?:chq|cheque|चेक)\.?\s*(?:no\.?\s*)?(?::\s*)?(\d{6})\b", re.IGNORECASE)
_REFERENCE = re.compile(r"\b(?=[A-Z0-9]*\d)(?=[A-Z0-9]*[A-Z])[A-Z0-9]{10,22}\b|\b\d{12}\b")
_IN_WORDS = re.compile(r"\b(?:by|cr|credit|dep|deposit|int|interest|neft cr|imps cr|upi cr)\b|जमा|ब्याज",
                       re.IGNORECASE)
_OUT_WORDS = re.compile(r"\b(?:to|dr|debit|wdl|withdrawal|chg|chgs|charges|atm)\b|निकासी|शुल्क",
                        re.IGNORECASE)
_CARRIED = re.compile(r"\b(?:b/?f|c/?f|brought forward|opening balance|carried forward)\b", re.IGNORECASE)


@dataclass(frozen=True)
class ParsedRow:
    value_date: date
    narration: str
    reference: str
    cheque_no: str
    direction: str            # in | out | "" (not known: she says which)
    amount: int               # whole rupees
    balance: int | None
    paise_rounded: bool


# ---- Dates and amounts ---------------------------------------------------------------------------

def parse_date(text: str) -> date | None:
    """Indian banks write the day first: 01/04/2026, 1-4-26, 01.04.2026, 01-Apr-2026, 2026-04-01."""
    match = _DATE.search(text.translate(_DIGITS))
    return _date_of(match) if match else None


def _date_of(match: re.Match) -> date | None:
    iso_y, iso_m, iso_d, d, m, y = match.groups()
    try:
        if iso_y:
            return date(int(iso_y), int(iso_m), int(iso_d))
        month = _MONTHS.get(m.lower()) if m.isalpha() else int(m)
        if month is None:
            return None
        year = int(y) + 2000 if len(y) == 2 else int(y)
        return date(year, month, int(d))
    except ValueError:
        return None


def parse_paise(text: str) -> int | None:
    """'1,23,456.50' -> 12345650 paise. A blank or a dash is None."""
    clean = text.translate(_DIGITS).strip().replace("₹", "").replace("Rs.", "").replace("Rs", "").strip()
    clean = re.sub(r"(?:cr|dr)\.?$", "", clean, flags=re.IGNORECASE).rstrip()
    if clean in ("", "-", "--", "—"):
        return None
    match = re.fullmatch(r"(-)?(\d{1,3}(?:,\d{2,3})+|\d+)(?:\.(\d{1,2}))?", clean)
    if not match:
        raise ValueError(f"not an amount: {text!r}")
    sign, whole, frac = match.groups()
    paise = int(whole.replace(",", "")) * 100 + (int((frac or "0").ljust(2, "0")))
    return -paise if sign else paise


def to_rupees(paise: int) -> tuple[int, bool]:
    """Whole rupees, half up, and whether paise were rounded away."""
    sign = -1 if paise < 0 else 1
    whole, left = divmod(abs(paise), 100)
    return sign * (whole + (1 if left >= 50 else 0)), left != 0


# ---- The passbook text ---------------------------------------------------------------------------

def _amounts(line: str) -> list[tuple[re.Match, int]]:
    found = list(_MONEY.finditer(line))
    with_paise = [m for m in found if m.group(2) is not None]
    keep = with_paise or [m for m in found if not m.group(1).startswith("0") and len(m.group(1).replace(",", "")) < 10]
    return [(m, int(m.group(1).replace(",", "")) * 100 + int((m.group(2) or "0").ljust(2, "0"))) for m in keep]


def _direction(words: str, amount: int, balance: int | None, before: int | None) -> str:
    if balance is not None and before is not None:
        if before + amount == balance:
            return "in"
        if before - amount == balance:
            return "out"
    marked_in, marked_out = bool(_IN_WORDS.search(words)), bool(_OUT_WORDS.search(words))
    if marked_in != marked_out:
        return "in" if marked_in else "out"
    return ""


def parse_passbook_text(text: str) -> list[ParsedRow]:
    """Each line with a date and an amount is a row: date, words, amount, then the balance."""
    rows: list[ParsedRow] = []
    before: int | None = None
    for raw in text.translate(_DIGITS)[:MAX_TEXT_CHARS].splitlines():
        line = " ".join(raw.split())
        match = _DATE.search(line)
        when = _date_of(match) if match else None
        rest = (line[:match.start()] + " " + line[match.end():]).strip() if match else line
        amounts = _amounts(rest)
        if _CARRIED.search(rest) and amounts:
            before = amounts[-1][1]           # a balance brought forward is not a row
            continue
        if when is None or not amounts:
            continue
        balance = amounts[-1][1] if len(amounts) >= 2 else None
        amount_match, amount = amounts[-2] if len(amounts) >= 2 else amounts[-1]
        if amount == 0:
            continue
        words = rest
        for m, _ in reversed(amounts):        # by position: "45.50" must not cut "10,545.50"
            words = words[:m.start()] + " " + words[m.end():]
        cheque = _CHEQUE.search(words)
        reference = _REFERENCE.search(words.upper())
        tail = rest[amount_match.end():amount_match.end() + 4]
        direction = "in" if re.match(r"\s*cr\b", tail, re.I) else "out" if re.match(r"\s*dr\b", tail, re.I) else \
            _direction(words, amount, balance, before)
        rupees_, rounded = to_rupees(amount)
        balance_rupees, balance_rounded = to_rupees(balance) if balance is not None else (None, False)
        rows.append(ParsedRow(when, " ".join(words.split())[:200], reference.group(0) if reference else "",
                              cheque.group(1) if cheque else "", direction, rupees_, balance_rupees,
                              rounded or balance_rounded))
        if balance is not None:
            before = balance
        elif before is not None and direction:
            before = before + amount if direction == "in" else before - amount
    return rows


# ---- The photo -----------------------------------------------------------------------------------

def read_photo(settings: Settings, image: bytes, content_type: str, *,
               transport: httpx.BaseTransport | None = None) -> str:
    """The text on the photo: from our own OCR server, else Google Cloud Vision."""
    if content_type not in IMAGE_TYPES:
        fail("photo_type", "bank_photo_type", 415)
    if not image or len(image) > MAX_IMAGE_BYTES:
        fail("photo_size", "bank_photo_size", 413)
    if not settings.ocr_server_url:
        if not settings.google_vision_api_key:
            fail("ocr_not_running", "bank_ocr_not_running", 503)
        from .vision import read_with_vision
        try:
            return read_with_vision(settings.google_vision_api_key, image,
                                    timeout=float(settings.voice_timeout_seconds) * 2, transport=transport)
        except ProviderError:
            raise api_error("ocr_failed", "bank_ocr_failed", 502) from None
    try:
        with client(float(settings.voice_timeout_seconds) * 2, transport) as http:
            response = call(NAME, lambda: http.post(f"{settings.ocr_server_url}/ocr", data={"languages": "hin+eng"},
                                                    files={"file": ("passbook", image, content_type)}))
        text = json_of(NAME, response).get("text")
    except ProviderError:
        fail("ocr_failed", "bank_ocr_failed", 502)
    if not isinstance(text, str):
        fail("ocr_failed", "bank_ocr_failed", 502)
    return text


def scan_passbook(session: Session, settings: Settings, account: BankAccount, *, created_by: str,
                  image: bytes | None = None, content_type: str = "", text: str | None = None,
                  transport: httpx.BaseTransport | None = None) -> tuple[list[BankStatementLine], int]:
    """`scan_passbook`: the photo (or text the phone read) becomes candidate rows, each to be read
    back. Returns the new rows and how many were already known."""
    from .statements import store_rows

    if image is not None:
        text = read_photo(settings, image, content_type, transport=transport)
    if not text or not text.strip():
        fail("nothing_read", "bank_nothing_read", 422)
    rows = parse_passbook_text(text)
    if not rows:
        fail("nothing_read", "bank_nothing_read", 422)
    return store_rows(session, account, rows, source="passbook", status=CANDIDATE, created_by=created_by)


def row_line(row: BankStatementLine) -> Line:
    """The row as she hears it, then the question."""
    from ..voice.readback import date_line

    key = {"in": "bank_row_in", "out": "bank_row_out"}.get(row.direction, "bank_row_which")
    what, question = say(key, date=date_line(row.value_date.isoformat()), amount=row.amount), say("rb_question")
    if row.paise_rounded:
        rounded = say("bank_row_paise")
        what = Line(f"{what.speak} {rounded.speak}", f"{what.show} {rounded.show}")
    return Line(f"{what.speak} {question.speak}", f"{what.show} {question.show}")


def confirm_row(session: Session, row: BankStatementLine, *, said: str,
                direction: str | None = None) -> BankStatementLine:
    """After the read-back: "haan" makes the row usable; "nahi" throws it away. A row whose direction
    the passbook did not show needs her to say which (`direction`: in or out)."""
    from ..voice.parse.intents import NO, YES, yes_no

    if row.status != CANDIDATE:
        fail("not_pending", "group_tx_not_pending", 409)
    answer = yes_no(said)
    if answer == NO:
        row.status = DISCARDED
    elif answer != YES:
        fail("say_again", "turn_say_again", 422)
    else:
        if direction is not None:
            if direction not in ("in", "out"):
                fail("direction_needed", "bank_row_direction", 422)
            row.direction = direction
        if not row.direction:
            fail("direction_needed", "bank_row_direction", 422)
        row.status = OPEN
    session.add(row)
    session.flush()
    return row
