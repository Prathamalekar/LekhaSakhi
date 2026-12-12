"""`set_preferences`: how she wants her messages, changed by voice.

Her choices are a channel (a written WhatsApp message, a voice note for members who do not read, or
none), the language they are said in, and the hour reminders come. She says them ("आवाज़ वाला संदेश,
मराठी में, शाम छह बजे"); fixed keyword rules hear them (no model), the choices are read back, and
they count only after her "haan". A change is a new version; the newest kept one counts.

Quiet hours: nothing is sent from 9 at night until 8 in the morning (ours), so a reminder hour is
between 8 in the morning and 8 at night.
"""

from __future__ import annotations

from sqlmodel import Session, select

from ..core.audit import audit
from ..core.errors import fail
from ..core.language import DEFAULT_LANGUAGE, spoken_languages
from ..core.phrases import Line, count_line, say
from ..core.time import now
from ..voice.parse.normalize import tokenize
from ..voice.parse.numbers import find_numbers
from .models import CHANNELS, NO_MESSAGES, VOICE_NOTE, WHATSAPP, Preference

DRAFT, KEPT, DROPPED = "draft", "kept", "dropped"
QUIET_FROM, QUIET_UNTIL = 21, 8         # ours: nothing between 9 pm and 8 am, India time
DEFAULT_HOUR = 9
MAX_SAID = 200

VOICE_WORDS = {"आवाज", "आवाज़", "avaj", "awaaz", "awaz", "voice", "वॉइस", "बोलकर", "bolkar", "सुनकर", "sunkar",
               "ऑडियो", "audio"}
TEXT_WORDS = {"लिखकर", "likhkar", "लिख", "likh", "लिखा", "likha", "text", "टेक्स्ट", "पढ़कर", "padhkar"}
NONE_WORDS = {"बंद", "band", "मत", "mat"}
LANGUAGE_WORDS = {"हिंदी": "hi", "हिन्दी": "hi", "hindi": "hi", "मराठी": "mr", "marathi": "mr"}
HOUR_WORDS = {"बजे", "baje"}
LATER_WORDS = {"शाम", "sham", "दोपहर", "dopahar", "dophar", "रात", "rat"}     # an hour after noon


def quiet(hour: int) -> bool:
    """Is this India-time hour inside quiet hours?"""
    return hour >= QUIET_FROM or hour < QUIET_UNTIL


def defaults(member) -> Preference:
    """Before she chose: a written message in her registered language, at 9 in the morning."""
    language = member.language if member.language in spoken_languages() else DEFAULT_LANGUAGE
    return Preference(group_id=member.group_id, member_id=member.id, channel=WHATSAPP, language=language,
                      remind_hour=DEFAULT_HOUR, status=KEPT, created_by="default")


def preferences_of(session: Session, member) -> Preference:
    """Her newest kept choices, or the defaults."""
    newest = (Preference.created_at.desc(), Preference.id.desc())  # type: ignore[union-attr]
    found = session.exec(select(Preference).where(Preference.member_id == member.id, Preference.status == KEPT)
                         .order_by(*newest)).first()
    return found or defaults(member)


def hear(words: str) -> dict:
    """Her words -> the choices she said: channel, language, remind_hour (each only when heard)."""
    tokens = tokenize(words)
    heard = set(tokens) | {w.strip(".,!?।") for w in (words or "").lower().split()}
    out: dict = {}
    if heard & VOICE_WORDS:
        out["channel"] = VOICE_NOTE
    elif heard & TEXT_WORDS:
        out["channel"] = WHATSAPP
    elif heard & NONE_WORDS:
        out["channel"] = NO_MESSAGES
    languages = {LANGUAGE_WORDS[w] for w in heard if w in LANGUAGE_WORDS} & set(spoken_languages())
    if len(languages) == 1:
        out["language"] = languages.pop()
    if heard & HOUR_WORDS:
        hours = [s.value for s in find_numbers(tokens)[0] if 1 <= s.value <= 24]
        if hours:
            hour = hours[0] % 24
            out["remind_hour"] = hour + 12 if heard & LATER_WORDS and hour < 12 else hour
    return out


def set_preferences(session: Session, member, *, words: str = "", channel: str | None = None,
                    language: str | None = None, remind_hour: int | None = None, by: str) -> Preference:
    """A draft of her new choices: what she said, then any chosen on the screen, over her current ones."""
    chosen = hear(words) if words.strip() else {}
    chosen.update({k: v for k, v in (("channel", channel), ("language", language), ("remind_hour", remind_hour))
                   if v is not None})
    if not chosen:
        fail("preferences_unclear", "notify_pref_unclear", 422)
    if chosen.get("channel", WHATSAPP) not in CHANNELS:
        fail("channel_unknown", "notify_pref_unclear", 422)
    if chosen.get("language", DEFAULT_LANGUAGE) not in spoken_languages():
        fail("language_unknown", "voice_language_unknown", 422)
    hour = chosen.get("remind_hour", DEFAULT_HOUR)
    if not isinstance(hour, int) or not 0 <= hour <= 23 or quiet(hour):
        fail("quiet_hours", "notify_pref_quiet", 422)
    current = preferences_of(session, member)
    row = Preference(group_id=member.group_id, member_id=member.id,
                     channel=chosen.get("channel", current.channel), language=chosen.get("language", current.language),
                     remind_hour=chosen.get("remind_hour", current.remind_hour),
                     said=" ".join(words.split())[:MAX_SAID], created_by=by)
    session.add(row)
    session.flush()
    audit(session, "notify_preference_drafted", by, row.id, {"channel": row.channel, "language": row.language})
    return row


def hour_line(hour: int) -> Line:
    """8 -> "सुबह आठ बजे"; 18 -> "शाम छह बजे"."""
    part = "morning" if hour < 12 else "afternoon" if hour < 16 else "evening"
    return say(f"notify_hour_{part}", hour=count_line(hour if hour <= 12 else hour - 12))


def describe(row: Preference) -> Line:
    """Her choices in one line: channel, language, hour."""
    return say("notify_pref_line", channel=say(f"notify_channel_{row.channel}"),
               language=say(f"notify_language_{row.language}"), hour=hour_line(row.remind_hour))


def read_back(row: Preference) -> list[Line]:
    return [describe(row), say("notify_pref_question")]


def answer_preferences(session: Session, row: Preference, decision: str | None, person_id: str) -> str:
    """Her reply to the read-back: kept | dropped | unclear | already."""
    if row.status != DRAFT:
        return "already"
    if decision not in ("yes", "no"):
        return "unclear"
    row.status = KEPT if decision == "yes" else DROPPED
    row.confirmed_at = now() if decision == "yes" else None
    session.add(row)
    audit(session, f"notify_preference_{row.status}", person_id, row.id, {})
    return row.status
