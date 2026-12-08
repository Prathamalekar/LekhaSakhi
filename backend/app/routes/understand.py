"""POST /api/understand: what did she say? Runs only the parser the app is waiting for."""

from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from ..language import intents
from ..language.amounts import (CLEAR, ONLY_TOTAL, TOO_NOISY, TWO_SPEAKERS, Alternative,
                                AmountsResult, parse_best)
from ..core.phrases import Line, say
from ..language.speak_numbers import heard_amounts, read_back
from ..ledger.engine import Payment, normalise_payment, payment_from_total, unusual_reasons
from ..models import Member
from ..registry.members import variants_by_member
from ..core.errors import ApiError
from ..schemas import UnderstandIn, UnderstandOut
from .utterances import add_utterance
from .common import (aliases_of, balance_line, balance_of, get_session, log_event, name_of, phrase,
                     rules_of, the_group, the_meeting, the_member)

router = APIRouter()


def _alternatives(body: UnderstandIn) -> list[Alternative]:
    if body.alternatives:
        return [Alternative(a.text, a.confidence) for a in body.alternatives]
    if body.transcript.strip():
        return [Alternative(body.transcript, body.confidence or 0.0)]
    return []


def _amounts(body: UnderstandIn, session: Session, alts: list[Alternative]) -> UnderstandOut:
    if body.member_id is None:
        raise ApiError(422, "member_required", "member_id is needed to understand amounts.")
    member = the_member(session, body.member_id)
    group = the_group(session)
    everyone = session.exec(select(Member).where(Member.group_id == group.id)).all()
    variants = variants_by_member(session, group.id)
    r: AmountsResult = parse_best(alts, members=[aliases_of(m, variants.get(m.id)) for m in everyone])
    out = UnderstandOut(result=r.kind, savings=r.savings, repayment=r.repayment, fine=r.fine,
                        total=r.total, warnings=r.warnings, transcript=r.transcript)

    if r.kind == TOO_NOISY:
        out.line = phrase(say("too_noisy"))
    elif r.kind == TWO_SPEAKERS:
        out.line = phrase(say("one_at_a_time"))
    elif r.kind in (ONLY_TOTAL, CLEAR):
        balance, rules = balance_of(session, member), rules_of(session, group)
        if r.kind == ONLY_TOTAL:
            # By definition: bachat first (the group's amount), the rest is kisht if she has a loan.
            payment, moved = payment_from_total(r.total, balance, rules), []
            out.warnings.append("split_by_rule")
        else:
            payment, moved = normalise_payment(Payment(**r.amounts()), balance, rules)
        out.result = CLEAR
        out.savings = payment.savings or None
        out.repayment = payment.repayment or None
        out.fine = payment.fine or None
        out.total = payment.total
        out.unusual = moved + unusual_reasons(payment, balance, rules)
        explain = [say(f"explain_{m}", name=name_of(member)) for m in moved]
        rb = read_back(name_of(member), out.savings, out.repayment, out.fine)
        if [u for u in out.unusual if u not in moved]:
            out.result = "unusual"
            heard, unusual = heard_amounts(out.savings, out.repayment, out.fine), say("unusual")
            rb = Line(f"{heard.speak}। {unusual.speak}", f"{heard.show}. {unusual.show}")
        out.line = phrase(Line(" ".join([*(e.speak for e in explain), rb.speak]), " ".join([*(e.show for e in explain), rb.show])))
    elif r.amounts():   # unclear, but with a guess (e.g. low confidence)
        out.line = phrase(say("maybe_heard", heard=heard_amounts(r.savings, r.repayment, r.fine)))
    else:               # unclear, nothing to guess from
        out.line = phrase(say("too_noisy"))
    return out


def _first_answer(alts: list[Alternative], parse):
    for alt in alts:
        answer = parse(alt.text)
        if answer is not None:
            return answer, alt.text
    return None, (alts[0].text if alts else "")


@router.post("/understand", response_model=UnderstandOut)
def understand(body: UnderstandIn, session: Session = Depends(get_session)) -> UnderstandOut:
    the_meeting(session, body.meeting_id)
    alts = _alternatives(body)

    if body.expect == "amounts":
        out = _amounts(body, session, alts)
    elif body.expect == "yes_no":
        answer, text = _first_answer(alts, intents.yes_no)
        out = UnderstandOut(result=answer or "unclear", answer=answer, transcript=text)
    elif body.expect == "field":
        answer, text = _first_answer(alts, intents.which_field)
        line = say("say_correct_amount") if answer else say("which_wrong")
        out = UnderstandOut(result="ok" if answer else "unclear", answer=answer,
                            transcript=text, line=phrase(line))
    elif body.expect in ("one_amount", "cash_count"):
        parse = intents.one_amount if body.expect == "one_amount" else intents.cash_count
        answer, text = _first_answer(alts, parse)
        out = UnderstandOut(result="ok" if answer is not None else "unclear", answer=answer,
                            transcript=text, line=None if answer is not None else phrase(say("too_noisy")))
    elif body.expect == "notes_action":
        answer, text = _first_answer(alts, intents.notes_action)
        out = UnderstandOut(result="ok" if answer else "unclear", answer=answer, transcript=text,
                            line=None if answer else phrase(say("notes_remove_or_correct")))
    else:  # balance_question: balances are spoken only when she asks
        answer, text = _first_answer(alts, intents.balance_question)
        out = UnderstandOut(result="ok" if answer else "unclear", answer=answer, transcript=text)
        if answer and body.member_id is not None:
            amount, line = balance_line(session, the_member(session, body.member_id), answer)
            out.line = phrase(line)

    if not alts:
        out.result, out.line = "too_noisy", phrase(say("too_noisy"))
    elif body.expect == "amounts" and body.member_id is not None:
        # Payment turns go into the meeting transcript too (the notes never send them to Gemini).
        top = alts[0]
        add_utterance(session, body.meeting_id, "payment_turn", top.text, body.member_id,
                      [a.__dict__ for a in alts[1:]], top.confidence, body.source)
    log_event(session, "heard", body.meeting_id, body.member_id, expect=body.expect, source=body.source,
              alternatives=[a.__dict__ for a in alts])
    log_event(session, "understood", body.meeting_id, body.member_id, expect=body.expect,
              result=out.result, answer=out.answer, savings=out.savings, repayment=out.repayment,
              fine=out.fine, total=out.total, warnings=out.warnings, unusual=out.unusual)
    session.commit()
    return out
