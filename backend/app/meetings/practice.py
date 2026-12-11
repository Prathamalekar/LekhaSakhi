"""Practice meetings (`start_practice_meeting`): training on a copy of the group's balances.

The copy is taken when practice starts and lives only in the practice_meeting row. Turns use
the same rules as a real meeting (read back, "haan"), but nothing here posts to the ledger,
makes a proposal, or appears in any meeting list or LokOS export. Every line it says starts with
"अभ्यास" so nobody mistakes it for the real books.
"""

from __future__ import annotations

import json
from typing import Any

from sqlmodel import Session, select

from ..core.errors import api_error, fail
from ..core.phrases import Line, say
from ..core.time import now
from ..voice.readback import read_back
from ..ledger.engine import Balance, GroupRules, Payment, apply_confirmed, confirm, normalise_payment, plan_entries
from ..ledger.positions import positions
from ..registry.bylaws import bylaws_on
from .attendance import active_members
from .models import PracticeMeeting
from .turns import name_of

OPEN, ENDED = "open", "ended"


def _state(pm: PracticeMeeting) -> dict[str, Any]:
    return json.loads(pm.state)


def _save(session: Session, pm: PracticeMeeting, state: dict[str, Any]) -> None:
    pm.state = json.dumps(state, ensure_ascii=False, sort_keys=True)
    session.add(pm)
    session.flush()


def _practice(line: Line) -> Line:
    tag = say("practice_tag")
    return Line(f"{tag.speak} {line.speak}", f"{tag.show} {line.show}")


def start_practice_meeting(session: Session, group_id: str, *, day, started_by: str) -> PracticeMeeting:
    """Copy today's members, balances and rules. An earlier open practice for the group ends."""
    for old in session.exec(select(PracticeMeeting).where(PracticeMeeting.group_id == group_id,
                                                          PracticeMeeting.status == OPEN)).all():
        old.status, old.ended_at = ENDED, now()
        session.add(old)
    rules = bylaws_on(session, group_id, day).rules
    held = positions(session, group_id)
    members = {}
    for m in active_members(session, group_id):
        spoken, shown = name_of(m)
        position = held.get(m.id)
        members[m.id] = {"name": [spoken, shown], "savings": position.savings_total if position else 0,
                         "loan": position.loan if position else 0}
    state = {"rules": {"savings": rules.compulsory_savings, "rate": rules.loan_interest_percent_per_month,
                       "per_month": rules.meetings_per_month},
             "members": members, "turns": [], "waiting": None}
    pm = PracticeMeeting(group_id=group_id, state="{}", started_by=started_by)
    _save(session, pm, state)
    return pm


def get_practice(session: Session, practice_id: str) -> PracticeMeeting:
    pm = session.get(PracticeMeeting, practice_id)
    if pm is None:
        raise api_error("unknown_practice", "practice_unknown", 404)
    return pm


def _open(pm: PracticeMeeting) -> dict[str, Any]:
    if pm.status != OPEN:
        fail("practice_ended", "practice_ended", 409)
    return _state(pm)


def _rules(state: dict[str, Any]) -> GroupRules:
    r = state["rules"]
    return GroupRules(r["savings"], r["rate"], r["per_month"])


def practice_turn(session: Session, pm: PracticeMeeting, member_id: str, payment: Payment) -> Line:
    """Her practice turn: what she said is read back, waiting for "haan"."""
    state = _open(pm)
    member = state["members"].get(member_id)
    if member is None:
        fail("unknown_member", "attendance_unknown_member", 422)
    balance = Balance(member["savings"], member["loan"])
    payment, _ = normalise_payment(payment, balance, _rules(state))
    if not payment.total:
        fail("nothing_to_save", "turn_nothing", 422)
    state["waiting"] = {"member_id": member_id, "savings": payment.savings, "repayment": payment.repayment,
                        "fine": payment.fine}
    _save(session, pm, state)
    name = tuple(member["name"])
    return _practice(read_back(name, payment.savings or None, payment.repayment or None, payment.fine or None))


def practice_confirm(session: Session, pm: PracticeMeeting, said: str) -> Line:
    """"haan" changes the copy's balances; "nahi" drops it so she can say it again."""
    from ..voice.parse.intents import NO, YES, yes_no

    state = _open(pm)
    waiting = state.get("waiting")
    if waiting is None:
        raise api_error("nothing_pending", "turn_nothing_pending", 409)
    answer = yes_no(said)
    if answer == NO:
        state["waiting"] = None
        _save(session, pm, state)
        return _practice(say("practice_say_again"))
    if answer != YES:
        fail("say_again", "turn_say_again", 422)
    member = state["members"][waiting["member_id"]]
    balance = Balance(member["savings"], member["loan"])
    payment = Payment(waiting["savings"], waiting["repayment"], waiting["fine"])
    entries = confirm(plan_entries(payment, balance, _rules(state), member_id=waiting["member_id"]))
    after = apply_confirmed(balance, entries)
    member["savings"], member["loan"] = after.savings_total, after.loan_principal
    state["turns"].append({**waiting, "rows": [[e.type, e.amount] for e in entries]})
    state["waiting"] = None
    _save(session, pm, state)
    return _practice(say("saved"))


def practice_summary(pm: PracticeMeeting) -> dict[str, Any]:
    state = _state(pm)
    turns = state["turns"]
    return {"id": pm.id, "status": pm.status, "turns": len(turns),
            "collected": sum(t["savings"] + t["repayment"] + t["fine"] for t in turns),
            "members": {m: {"savings": v["savings"], "loan": v["loan"]} for m, v in state["members"].items()},
            "waiting": state["waiting"]}


def end_practice(session: Session, pm: PracticeMeeting) -> PracticeMeeting:
    _open(pm)
    pm.status, pm.ended_at = ENDED, now()
    session.add(pm)
    session.flush()
    return pm
