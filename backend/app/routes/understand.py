"""POST /api/understand: what did she say? Runs only the parser the app is waiting for.

When the rules can't read a payment and LLM_PROVIDER=gemini is set, `llm_extract` may label the
numbers our parser heard; that draft is read back like any other and waits for her "haan".
"""

from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from ..core.settings import Settings
from ..voice import services
from ..voice.llm_extract import PAYMENT as PAYMENT_SCHEMA, llm_extract
from ..voice.parse import intents
from ..voice.parse.amounts import (CLEAR, ONLY_TOTAL, TOO_NOISY, TWO_SPEAKERS, Alternative,
                                AmountsResult, parse_best)
from ..voice.parse.classify import IntentContext, classify_intent
from ..voice.parse.names import NameIndex, person_from_row
from ..core.phrases import Line, say
from ..voice.readback import heard_amounts, read_back
from ..ledger.engine import Balance, GroupRules, Payment, normalise_payment, payment_from_total, unusual_reasons
from ..models import Member
from ..registry.members import variants_by_member
from ..core.errors import ApiError
from ..schemas import UnderstandIn, UnderstandOut
from .utterances import add_utterance
from .common import (aliases_of, balance_line, balance_of, get_session, get_settings, log_event, name_of, phrase,
                     rules_of, the_group, the_meeting, the_member)

router = APIRouter()


def get_extractor(settings: Settings = Depends(get_settings)):
    return services.extractor_for(settings)


def _join(*lines: Line) -> Line:
    return Line(" ".join(x.speak for x in lines), " ".join(x.show for x in lines))


def _from_draft(alts: list[Alternative], member, directory, extractor) -> AmountsResult | None:
    """The model's labels for the numbers in her first alternative, if they pass every check
    and don't name someone else."""
    draft = llm_extract(alts[0].text, PAYMENT_SCHEMA, IntentContext("turn"), extractor=extractor,
                        directory=directory)
    if draft is None:
        return None
    named = draft.member
    if named is not None and (named.member is None or named.member.id != member.id):
        return None                            # named someone else, or no one we know: ask again
    r = AmountsResult(kind=CLEAR, transcript=alts[0].text, warnings=["llm_draft"], **draft.amounts)
    r.total = sum(draft.amounts.values())
    return r


def _alternatives(body: UnderstandIn) -> list[Alternative]:
    if body.alternatives:
        return [Alternative(a.text, a.confidence) for a in body.alternatives]
    if body.transcript.strip():
        return [Alternative(body.transcript, body.confidence or 0.0)]
    return []


def _amounts(body: UnderstandIn, session: Session, alts: list[Alternative], extractor=None) -> UnderstandOut:
    if body.member_id is None:
        raise ApiError(422, "member_required", "member_id is needed to understand amounts.")
    member = the_member(session, body.member_id)
    group = the_group(session)
    everyone = session.exec(select(Member).where(Member.group_id == group.id)).all()
    variants = variants_by_member(session, group.id)
    r: AmountsResult = parse_best(alts, members=[aliases_of(m, variants.get(m.id)) for m in everyone])
    if not r.valid and r.kind not in (TWO_SPEAKERS, TOO_NOISY) and alts and extractor is not None:
        r = _from_draft(alts, member, [person_from_row(m, variants.get(m.id, ())) for m in everyone], extractor) or r
    return amounts_answer(r, name_of(member), balance_of(session, member), rules_of(session, group))


def amounts_answer(r: AmountsResult, name: tuple[str, str], balance: Balance, rules: GroupRules) -> UnderstandOut:
    """What the parser heard, turned into her turn by the group's rules and read back. Pure: the
    phone runs the same steps offline (frontend/src/voice/understand.ts, checked by the fixtures
    `python -m app.voice.phone_fixtures` writes)."""
    out = UnderstandOut(result=r.kind, savings=r.savings, repayment=r.repayment, fine=r.fine,
                        voluntary=r.voluntary, other=r.other, total=r.total, warnings=r.warnings,
                        transcript=r.transcript)
    other = say("rb_other_separately", amount=r.other) if r.other else None
    turn_amounts = r.valid and (r.kind == ONLY_TOTAL or any((r.savings, r.repayment, r.fine, r.voluntary)))

    if r.kind == TOO_NOISY:
        out.line = phrase(say("too_noisy"))
    elif r.kind == TWO_SPEAKERS:
        out.line = phrase(say("one_at_a_time"))
    elif r.valid and not turn_amounts:          # only another receipt (a fee): not part of her turn
        out.result, out.total = "other_receipt", None
        out.line = phrase(other)
    elif r.kind in (ONLY_TOTAL, CLEAR):
        if r.kind == ONLY_TOTAL:
            # By definition: bachat first (the group's amount), the rest is kisht if she has a loan.
            payment, moved = payment_from_total(r.total, balance, rules), []
            out.warnings.append("split_by_rule")
        else:
            # Voluntary savings go into her savings (the turn has one savings amount); the read-back
            # says which part was voluntary. Another receipt is left out of the turn.
            if r.voluntary:
                out.warnings.append("voluntary_in_savings")
            if r.other:
                out.warnings.append("other_receipt_separate")
            said = Payment(savings=(r.savings or 0) + (r.voluntary or 0), repayment=r.repayment or 0, fine=r.fine or 0)
            payment, moved = normalise_payment(said, balance, rules)
        out.result = CLEAR
        out.savings = payment.savings or None
        out.repayment = payment.repayment or None
        out.fine = payment.fine or None
        out.total = payment.total
        out.unusual = moved + unusual_reasons(payment, balance, rules)
        explain = [say(f"explain_{m}", name=name) for m in moved]
        voluntary = r.voluntary if r.voluntary and out.savings and r.voluntary <= out.savings else None
        rb = read_back(name, out.savings, out.repayment, out.fine, voluntary=voluntary)
        if [u for u in out.unusual if u not in moved]:
            out.result = "unusual"
            heard, unusual = heard_amounts(out.savings, out.repayment, out.fine), say("unusual")
            if voluntary:            # the voluntary part is often why the savings look unusual: say it
                note = say("rb_voluntary_note", amount=voluntary)
                heard = Line(f"{heard.speak}। {note.speak}", f"{heard.show}. {note.show}")
            rb = Line(f"{heard.speak}। {unusual.speak}", f"{heard.show}. {unusual.show}")
        out.line = phrase(_join(*explain, *([other] if other else []), rb))
    elif r.amounts():   # unclear, but with a guess (e.g. low confidence)
        out.line = phrase(say("maybe_heard", heard=heard_amounts(r.savings, r.repayment, r.fine)))
    else:               # unclear, nothing to guess from
        out.line = phrase(say("too_noisy"))
    return out


def _member(session: Session, alts: list[Alternative]) -> UnderstandOut:
    """`match_member` over the alternatives: the first one naming exactly one member wins."""
    from ..voice.parse.names import match_member
    group = the_group(session)
    variants = variants_by_member(session, group.id)
    index = NameIndex(person_from_row(m, variants.get(m.id, ()))
                      for m in session.exec(select(Member).where(Member.group_id == group.id)).all())
    matches = [match_member(a.text, index) for a in alts]
    found = next((m for m in matches if m.member is not None), None)
    if found is not None:
        person = found.member
        return UnderstandOut(result="ok", answer=person.id, confidence=found.confidence, transcript=found.heard,
                             line=phrase(say("voice_member_heard", name=(person.name_devanagari, person.name_roman))))
    torn = next((m for m in matches if m.candidates), None)
    out = UnderstandOut(result="unclear", transcript=alts[0].text if alts else "",
                        confidence=max((m.confidence for m in matches), default=0.0))
    if torn is not None:
        a, b = torn.candidates[:2]
        out.candidates = [a.id, b.id]
        out.line = phrase(say("voice_which_member", first=Line(a.name_devanagari, a.name_roman),
                              second=Line(b.name_devanagari, b.name_roman)))
    else:
        out.line = phrase(say("voice_who_again"))
    return out


def _first_answer(alts: list[Alternative], parse):
    for alt in alts:
        answer = parse(alt.text)
        if answer is not None:
            return answer, alt.text
    return None, (alts[0].text if alts else "")


@router.post("/understand", response_model=UnderstandOut)
def understand(body: UnderstandIn, session: Session = Depends(get_session),
               extractor=Depends(get_extractor)) -> UnderstandOut:
    the_meeting(session, body.meeting_id)
    alts = _alternatives(body)

    if body.expect == "amounts":
        out = _amounts(body, session, alts, extractor)
    elif body.expect == "intent":
        context = IntentContext(body.waiting_for)
        answer, text = _first_answer(alts, lambda t: classify_intent(t, context))
        out = UnderstandOut(result="ok" if answer else "unclear", answer=answer, transcript=text)
    elif body.expect == "member":
        out = _member(session, alts)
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
              fine=out.fine, voluntary=out.voluntary, other=out.other, total=out.total,
              warnings=out.warnings, unusual=out.unusual)
    session.commit()
    return out
