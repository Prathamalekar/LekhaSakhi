"""Queue a message to her own phone, build its words from the books, and send it.

- `queue_receipt`: after her turn's "haan" (meetings.turns.confirm_turn), when she agreed to
  WhatsApp receipts and has a phone number. Once per journal entry, however often it syncs.
- `plan_reminders`: hourly; at her hour (notify.preferences), the day before a planned meeting (with
  her instalment due that day, if any) or before an instalment falls due on another day. One reminder
  per need, never in quiet hours.
- `send_due`: the worker sends what is queued (jobs.tasks.send_messages), never in quiet hours.
- `send_voice_note`: for a member who chose voice notes, the same message as a WhatsApp audio
  message. Twilio fetches the audio from PUBLIC_URL with a one-off token (`voice_note_audio`); it is
  spoken from the books when fetched, in her language, and never stored.
- `balance_call`: she asks, and her phone rings with her savings and loan read out.

Every message is in her language (her preferences), as written by its phrase file. Nothing here is
logged with a number or a name; Twilio sees only her number and her own words.
"""

from __future__ import annotations

import hashlib
import json
import secrets
from datetime import date, datetime, timedelta

import httpx
from sqlmodel import Session, select

from ..core.errors import api_error, fail
from ..core.ids import new_id
from ..core.language import speaking
from ..core.phrases import Line, say
from ..core.settings import READY, Settings
from ..core.time import now, today as today_in, zone
from ..voice.providers.base import ProviderError
from ..voice.readback import date_line, format_rupees
from .models import (BALANCE_CALL, CALL, DUE, FAILED, LATE, MAX_ATTEMPTS, NO_MESSAGES, NO_PHONE, NOT_SET, QUEUED,
                     RECEIPT, REMINDER, SENT, VOICE_NOTE, WHATSAPP, Message)
from .preferences import preferences_of, quiet
from .twilio import e164, place_call, send_whatsapp, twiml

CONSENT = "whatsapp_receipts"
VOICE_PATH = "/api/v1/notify/voice/{token}.mp3"
MEDIA_FOR = timedelta(days=2)       # how long Twilio may fetch a voice note's audio
DATED = (REMINDER, DUE)             # late once their day has passed
RETRY = ("timeout", "rate_limit", "server", "unavailable")   # worth another try; a refused number is not
PARTS = (("savings", "notify_part_savings"), ("repayment", "notify_part_repayment"), ("fine", "notify_part_fine"))


def phone_of(member) -> str | None:
    """Her first valid Indian mobile number, as +91..., or None."""
    try:
        phones = json.loads(member.phones or "[]")
    except ValueError:
        return None
    for phone in phones if isinstance(phones, list) else []:
        number = e164(str(phone))
        if number:
            return number
    return None


def _channel(session: Session, member) -> str | None:
    """How she wants her messages (whatsapp | voice_note), or None: no consent, no phone or no messages."""
    from ..identity.consent import has_consent

    if member.status != "active" or phone_of(member) is None or not has_consent(session, member.id, CONSENT):
        return None
    channel = preferences_of(session, member).channel
    return None if channel == NO_MESSAGES else channel


def _queue(session: Session, member, kind: str, channel: str, ref: str, *, by: str) -> Message:
    found = session.exec(select(Message).where(Message.kind == kind, Message.member_id == member.id,
                                               Message.ref == ref)).first()
    if found is not None:
        return found
    message = Message(group_id=member.group_id, member_id=member.id, kind=kind, channel=channel, ref=ref, created_by=by)
    session.add(message)
    session.flush()
    return message


def queue_receipt(session: Session, member, entry_id: str, *, by: str) -> Message | None:
    """Her receipt for the entry her "haan" posted, when she wants receipts. Else nothing."""
    channel = _channel(session, member)
    if channel is None:
        return None
    return _queue(session, member, RECEIPT, channel, entry_id, by=by)


def _due_on(session: Session, member, day: date) -> int:
    """What she still owes on her loans' instalments falling due on `day`."""
    from ..loans.repayment import member_loans

    return sum(s.unpaid for state in member_loans(session, member.group_id, member.id).loans
               for s in state.live_slots() if s.due_on == day)


def queue_reminders(session: Session, group_id: str, today: date, *, hour: int | None = None,
                    by: str = "job") -> int:
    """A reminder for each member who wants one, the day before the group's next planned meeting
    (her instalment due that day goes in the same message), or before her instalment falls due on
    another day. With `hour`, only members whose reminder hour has come. Returns the reminders due."""
    from ..meetings.schedule import next_planned
    from ..registry.models import Member

    tomorrow = today + timedelta(days=1)
    meeting = next_planned(session, group_id, today) == tomorrow
    count = 0
    for member in session.exec(select(Member).where(Member.group_id == group_id).order_by(Member.id)).all():
        channel = _channel(session, member)
        if channel is None or (hour is not None and hour < preferences_of(session, member).remind_hour):
            continue
        if meeting:
            _queue(session, member, REMINDER, channel, tomorrow.isoformat(), by=by)
        elif _due_on(session, member, tomorrow) > 0:
            _queue(session, member, DUE, channel, tomorrow.isoformat(), by=by)
        else:
            continue
        count += 1
    return count


def plan_reminders(session: Session, settings: Settings, group_id: str, at: datetime, *, by: str = "job") -> int:
    """`plan_reminders`, run hourly: reminders at each member's hour, never in quiet hours."""
    local = at.astimezone(zone(settings.tz))
    if quiet(local.hour):
        return 0
    return queue_reminders(session, group_id, local.date(), hour=local.hour, by=by)


# ---- The words ---------------------------------------------------------------------------------

def _digits(amount: int) -> Line:
    """An amount as digits in both scripts: a message is read, not heard."""
    return Line(format_rupees(amount), format_rupees(amount))


def _join(lines: list[Line], sep: str = ", ") -> Line:
    return Line(sep.join(x.speak for x in lines), sep.join(x.show for x in lines))


def _text(line: Line) -> str:
    return f"{line.speak}\n{line.show}"


def _amount(amount: int, heard: bool) -> Line | int:
    """Heard: an int, which `say` turns into rupee words. Read: digits."""
    return amount if heard else _digits(amount)


def receipt_line(session: Session, message: Message, *, heard: bool = False) -> Line | None:
    """What her "haan" put in the books, from that entry's confirmed rows. None when nothing is left."""
    from ..ledger.engine import CONFIRMED, Entry, field_totals
    from ..models import Transaction

    rows = session.exec(select(Transaction).where(Transaction.entry_id == message.ref,
                                                  Transaction.member_id == message.member_id,
                                                  Transaction.status == CONFIRMED)).all()
    totals = field_totals([Entry(r.type, r.amount, r.status) for r in rows])
    parts = [say(key, amount=_amount(totals[field], heard)) for field, key in PARTS if totals.get(field)]
    if not parts:
        return None
    line = say("notify_receipt", amounts=_join(parts))
    if len(parts) > 1:
        line = _join([line, say("notify_receipt_total", amount=_amount(sum(totals.values()), heard))], " ")
    return line


def reminder_line(session: Session, message: Message, *, heard: bool = False) -> Line:
    """The meeting tomorrow (and her instalment due that day), or her instalment alone."""
    from ..registry.models import Group, Member

    day = date.fromisoformat(message.ref)
    due = _due_on(session, session.get(Member, message.member_id), day)
    if message.kind == DUE:
        return say("notify_due", date=date_line(day), amount=_amount(due, heard))
    group = session.get(Group, message.group_id)
    line = say("notify_reminder", date=date_line(day), group=Line(group.name, group.name))
    return _join([line, say("notify_reminder_due", amount=_amount(due, heard))], " ") if due else line


def message_line(session: Session, message: Message, *, heard: bool = False) -> Line | None:
    """The message's words in her language, from the books as they are now. None: nothing to say."""
    from ..registry.models import Member

    with speaking(preferences_of(session, session.get(Member, message.member_id)).language):
        if message.kind == RECEIPT:
            return receipt_line(session, message, heard=heard)
        return reminder_line(session, message, heard=heard)


def receipt_text(session: Session, message: Message) -> str | None:
    line = message_line(session, message)
    return None if line is None else _text(line)


def balance_sentence(session: Session, member) -> str:
    """Her savings and loan in words, for the call's Hindi voice."""
    from ..meetings.turns import balance_now

    balance = balance_now(session, member)
    if balance.loan_principal:
        return say("notify_call", savings=balance.savings_total, loan=balance.loan_principal).speak
    return say("notify_call_no_loan", savings=balance.savings_total).speak


# ---- Sending -----------------------------------------------------------------------------------

def _service(message: Message) -> str:
    return {CALL: "twilio_call", VOICE_NOTE: "voice_note"}.get(message.channel, "twilio_whatsapp")


def media_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def deliver(session: Session, settings: Settings, message: Message, today: date, *,
            transport: httpx.BaseTransport | None = None) -> str:
    """Try to send one queued message. Returns its new status."""
    from ..registry.models import Member

    member = session.get(Member, message.member_id)
    phone = phone_of(member) if member is not None else None
    if settings.status(_service(message)) != READY:
        message.status = NOT_SET
    elif phone is None:
        message.status = NO_PHONE
    elif message.kind in DATED and date.fromisoformat(message.ref) < today:
        message.status = LATE
    else:
        _send(session, settings, message, member, phone, transport)
    session.add(message)
    session.flush()
    return message.status


def _send(session: Session, settings: Settings, message: Message, member, phone: str,
          transport: httpx.BaseTransport | None) -> None:
    message.attempts += 1
    try:
        if message.kind == BALANCE_CALL:
            message.provider_id = place_call(settings, phone, twiml(balance_sentence(session, member)),
                                             transport=transport)
        else:
            line = message_line(session, message)
            if line is None:
                message.status, message.error = FAILED, "nothing"
                return
            media = send_voice_note(settings, message) if message.channel == VOICE_NOTE else None
            message.provider_id = send_whatsapp(settings, phone, _text(line), media_url=media, transport=transport)
    except ProviderError as exc:
        message.error = exc.kind
        retry = exc.kind in RETRY and message.attempts < MAX_ATTEMPTS and message.kind != BALANCE_CALL
        message.status = QUEUED if retry else FAILED
        return
    message.status, message.error, message.sent_at = SENT, "", now()


def send_voice_note(settings: Settings, message: Message) -> str:
    """`send_voice_note`: a fresh one-off token for this message's audio; its address for Twilio."""
    token = secrets.token_urlsafe(32)
    message.media_hash = media_hash(token)
    return settings.public_url + VOICE_PATH.format(token=token)


def voice_note_audio(session: Session, token: str, speaker):
    """The voice note's audio, spoken now from the books in her language. Refused when the token is
    unknown or older than MEDIA_FOR, or the message was not queued or sent."""
    from ..registry.models import Member
    from ..voice.speak import speak

    if not token or len(token) > 64:
        fail("not_found", "notify_voice_note_gone", 404)
    message = session.exec(select(Message).where(Message.media_hash == media_hash(token),
                                                 Message.channel == VOICE_NOTE)).first()
    if message is None or message.status not in (QUEUED, SENT) or now() - message.created_at > MEDIA_FOR:
        raise api_error("not_found", "notify_voice_note_gone", 404)
    language = preferences_of(session, session.get(Member, message.member_id)).language
    line = message_line(session, message, heard=True)
    if line is None:
        raise api_error("not_found", "notify_voice_note_gone", 404)
    return speak(line.speak, language, speaker=speaker, codec="mp3")


def send_due(session: Session, settings: Settings, at: datetime, *, limit: int = 100,
             transport: httpx.BaseTransport | None = None) -> dict[str, int]:
    """Send every queued message (oldest first), committing after each so none is sent twice. In quiet
    hours nothing is sent: it waits for the morning."""
    local = at.astimezone(zone(settings.tz))
    if quiet(local.hour):
        return {}
    today = local.date()
    due = session.exec(select(Message).where(Message.status == QUEUED).order_by(Message.created_at)
                       .limit(limit)).all()
    counts: dict[str, int] = {}
    for message in due:
        status = deliver(session, settings, message, today, transport=transport)
        session.commit()
        counts[status] = counts.get(status, 0) + 1
    return counts


def balance_call(session: Session, settings: Settings, member, *, by: str,
                 transport: httpx.BaseTransport | None = None) -> Message:
    """Ring her own phone and read out her balance, now. The caller commits."""
    if settings.status("twilio_call") != READY:
        fail("calls_not_set", "notify_calls_not_set", 503)
    if phone_of(member) is None:
        fail("no_phone", "notify_no_phone", 422)
    message = _queue(session, member, BALANCE_CALL, CALL, new_id(), by=by)
    deliver(session, settings, message, today_in(settings.tz), transport=transport)
    return message
