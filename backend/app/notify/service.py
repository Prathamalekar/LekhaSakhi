"""Queue a message to her own phone, build its words from the books, and send it.

- `queue_receipt`: after her turn's "haan" (meetings.turns.confirm_turn), when she agreed to
  WhatsApp receipts and has a phone number. Once per journal entry, however often it syncs.
- `queue_reminders`: the day before a planned meeting, to each active member with the same consent.
- `send_due`: the worker sends what is queued (jobs.tasks.send_messages).
- `balance_call`: she asks, and her phone rings with her savings and loan read out.

Nothing here is logged with a number or a name; Twilio sees only her number and her own words.
"""

from __future__ import annotations

import json
from datetime import date, timedelta

import httpx
from sqlmodel import Session, select

from ..core.errors import fail
from ..core.ids import new_id
from ..core.phrases import Line, say
from ..core.settings import READY, Settings
from ..core.time import now, today as today_in
from ..voice.providers.base import ProviderError
from ..voice.readback import date_line, format_rupees
from .models import (BALANCE_CALL, FAILED, LATE, MAX_ATTEMPTS, NO_PHONE, NOT_SET, QUEUED, RECEIPT, REMINDER, SENT,
                     Message)
from .twilio import e164, place_call, send_whatsapp, twiml

WHATSAPP, CALL = "whatsapp", "call"
CONSENT = "whatsapp_receipts"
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


def _wants_whatsapp(session: Session, member) -> bool:
    from ..identity.consent import has_consent

    return member.status == "active" and phone_of(member) is not None and has_consent(session, member.id, CONSENT)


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
    if not _wants_whatsapp(session, member):
        return None
    return _queue(session, member, RECEIPT, WHATSAPP, entry_id, by=by)


def queue_reminders(session: Session, group_id: str, today: date, *, by: str = "job") -> int:
    """A reminder to every member who wants one when the group's next planned meeting is tomorrow."""
    from ..meetings.schedule import next_planned
    from ..registry.models import Member

    meeting_day = next_planned(session, group_id, today)
    if meeting_day != today + timedelta(days=1):
        return 0
    members = session.exec(select(Member).where(Member.group_id == group_id).order_by(Member.id)).all()
    return sum(1 for m in members
               if _wants_whatsapp(session, m) and _queue(session, m, REMINDER, WHATSAPP, meeting_day.isoformat(), by=by))


# ---- The words ---------------------------------------------------------------------------------

def _digits(amount: int) -> Line:
    """An amount as digits in both scripts: a message is read, not heard."""
    return Line(format_rupees(amount), format_rupees(amount))


def _join(lines: list[Line], sep: str = ", ") -> Line:
    return Line(sep.join(x.speak for x in lines), sep.join(x.show for x in lines))


def _text(line: Line) -> str:
    return f"{line.speak}\n{line.show}"


def receipt_text(session: Session, message: Message) -> str | None:
    """What her "haan" put in the books, from that entry's confirmed rows. None when nothing is left."""
    from ..ledger.engine import CONFIRMED, Entry, field_totals
    from ..models import Transaction

    rows = session.exec(select(Transaction).where(Transaction.entry_id == message.ref,
                                                  Transaction.member_id == message.member_id,
                                                  Transaction.status == CONFIRMED)).all()
    totals = field_totals([Entry(r.type, r.amount, r.status) for r in rows])
    parts = [say(key, amount=_digits(totals[field])) for field, key in PARTS if totals.get(field)]
    if not parts:
        return None
    line = say("notify_receipt", amounts=_join(parts))
    if len(parts) > 1:
        line = _join([line, say("notify_receipt_total", amount=_digits(sum(totals.values())))], " ")
    return _text(line)


def reminder_text(session: Session, message: Message) -> str:
    from ..registry.models import Group

    group = session.get(Group, message.group_id)
    return _text(say("notify_reminder", date=date_line(message.ref), group=Line(group.name, group.name)))


def balance_sentence(session: Session, member) -> str:
    """Her savings and loan in words, for the call's Hindi voice."""
    from ..meetings.turns import balance_now

    balance = balance_now(session, member)
    if balance.loan_principal:
        return say("notify_call", savings=balance.savings_total, loan=balance.loan_principal).speak
    return say("notify_call_no_loan", savings=balance.savings_total).speak


# ---- Sending -----------------------------------------------------------------------------------

def _service(message: Message) -> str:
    return "twilio_call" if message.channel == CALL else "twilio_whatsapp"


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
    elif message.kind == REMINDER and date.fromisoformat(message.ref) < today:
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
            body = receipt_text(session, message) if message.kind == RECEIPT else reminder_text(session, message)
            if body is None:
                message.status, message.error = FAILED, "nothing"
                return
            message.provider_id = send_whatsapp(settings, phone, body, transport=transport)
    except ProviderError as exc:
        message.error = exc.kind
        retry = exc.kind in RETRY and message.attempts < MAX_ATTEMPTS and message.kind != BALANCE_CALL
        message.status = QUEUED if retry else FAILED
        return
    message.status, message.error, message.sent_at = SENT, "", now()


def send_due(session: Session, settings: Settings, today: date, *, limit: int = 100,
             transport: httpx.BaseTransport | None = None) -> dict[str, int]:
    """Send every queued message (oldest first), committing after each so none is sent twice."""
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
