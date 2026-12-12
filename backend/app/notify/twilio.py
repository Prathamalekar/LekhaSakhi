"""Twilio's REST API: a WhatsApp message (with a voice note) and a phone call that reads out a sentence.

Two calls, with the account SID and auth token as basic auth. Every failure becomes a
ProviderError naming its kind only: never the number, the text or the key.
"""

from __future__ import annotations

import re
from html import escape

import httpx

from ..core.settings import Settings
from ..voice.providers.base import ProviderError, call, client, json_of

API = "https://api.twilio.com/2010-04-01/Accounts"
PROVIDER = "twilio"
TIMEOUT = 15.0
VOICE = "Google.hi-IN-Standard-A"       # a Hindi voice Twilio's <Say> offers
INDIA_MOBILE = re.compile(r"^[6-9]\d{9}$")


def e164(phone: str) -> str | None:
    """An Indian mobile number as +91XXXXXXXXXX, or None when it is not one."""
    digits = re.sub(r"\D", "", phone or "")
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    return f"+91{digits}" if INDIA_MOBILE.match(digits) else None


def _whatsapp(number: str) -> str:
    return number if number.startswith("whatsapp:") else f"whatsapp:{number}"


def _post(settings: Settings, resource: str, form: dict[str, str], transport: httpx.BaseTransport | None) -> str:
    url = f"{API}/{settings.twilio_account_sid}/{resource}.json"
    auth = (settings.twilio_account_sid, settings.twilio_auth_token)
    with client(TIMEOUT, transport) as http:
        response = call(PROVIDER, lambda: http.post(url, data=form, auth=auth))
    sid = json_of(PROVIDER, response).get("sid")
    if not isinstance(sid, str) or not sid:
        raise ProviderError(PROVIDER, "invalid", f"{PROVIDER}: no id in the answer")
    return sid


def send_whatsapp(settings: Settings, to: str, body: str, *, media_url: str | None = None,
                  transport: httpx.BaseTransport | None = None) -> str:
    """Send one WhatsApp message from TWILIO_WHATSAPP_FROM, with an audio file Twilio fetches from
    `media_url` (a voice note) if given. Returns Twilio's message SID."""
    form = {"From": _whatsapp(settings.twilio_whatsapp_from), "To": _whatsapp(to), "Body": body}
    if media_url:
        form["MediaUrl"] = media_url
    return _post(settings, "Messages", form, transport)


def twiml(sentence: str, *, repeat: int = 2) -> str:
    """The call's script: the sentence in a Hindi voice, said `repeat` times with a pause between."""
    say = f'<Say language="hi-IN" voice="{VOICE}">{escape(sentence)}</Say>'
    return "<Response>" + '<Pause length="1"/>'.join([say] * repeat) + "</Response>"


def place_call(settings: Settings, to: str, script: str, *, transport: httpx.BaseTransport | None = None) -> str:
    """Ring `to` from TWILIO_CALL_FROM and play `script` (TwiML). Returns Twilio's call SID."""
    return _post(settings, "Calls", {"From": settings.twilio_call_from, "To": to, "Twiml": script}, transport)
