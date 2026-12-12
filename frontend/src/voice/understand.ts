// The phone's own POST /understand (section 9, parseLocal): what she said, with no network. The
// same steps as backend/app/routes/understand.py, and the same answer shape (UnderstandOut), so
// the turn machine cannot tell which one answered. What needs the server's books (her loan, the
// interest due, the group's savings amount) comes in from the snapshot; the parser never asks.
//
// Not here: the Gemini draft for an unclear payment (only online), and saving the words to the
// meeting transcript (the turn's own events carry them).
import { amountsOf, isValid, MAX_AMOUNT, parseBest, type Alternative, type AmountsResult } from './parse/amounts'
import { classifyIntent, type WaitingFor } from './parse/classify'
import { balanceQuestion, cashCount, notesAction, oneAmount, whichField, yesNo } from './parse/intents'
import { matchMember, NameIndex } from './parse/names'
import { heardAmounts, readBack, say, type Line, type Name } from './readback'

export type Expect = 'amounts' | 'yes_no' | 'field' | 'one_amount' | 'cash_count' | 'balance_question'
  | 'notes_action' | 'intent' | 'member'

/** The same fields as the server's UnderstandOut. */
export interface Understood {
  result: string
  savings: number | null
  repayment: number | null
  fine: number | null
  voluntary: number | null
  other: number | null
  total: number | null
  answer: string | number | null
  confidence: number | null
  candidates: string[]
  line: Line | null
  warnings: string[]
  unusual: string[]
  transcript: string
}

/** Her loan as the last sync left it: what the kisht rules need. */
export interface TurnBalance {
  loan_principal: number
  /** Interest she owes at this meeting (from her schedules, else the rule); the snapshot's dues.interest. */
  interest_now: number
}

/** The group's rules in force (bylaws): its savings amount per meeting. */
export interface TurnRules {
  savings_per_meeting: number
}

interface Payment { savings: number; repayment: number; fine: number }
const total = (p: Payment) => p.savings + p.repayment + p.fine

/** A total with no split: bachat first (up to the group's amount), the rest kisht if she has a loan. */
export function paymentFromTotal(amount: number, balance: TurnBalance, rules: TurnRules): Payment {
  if (balance.loan_principal === 0) return { savings: amount, repayment: 0, fine: 0 }
  const savings = Math.min(amount, rules.savings_per_meeting)
  return { savings, repayment: amount - savings, fine: 0 }
}

/** Kisht above her loan plus interest is her money all the same: it moves to her bachat. */
export function normalisePayment(p: Payment, balance: TurnBalance): [Payment, string[]] {
  const most = balance.loan_principal + balance.interest_now
  if (p.repayment <= most) return [p, []]
  const extra = p.repayment - most
  return [{ savings: p.savings + extra, repayment: most, fine: p.fine }, [most === 0 ? 'no_loan_kisht_to_bachat' : 'extra_kisht_to_bachat']]
}

/** Why an amount looks off. Unusual means ask her, never refuse. */
export function unusualReasons(p: Payment, balance: TurnBalance, rules: TurnRules): string[] {
  const reasons: string[] = []
  if (p.savings !== rules.savings_per_meeting) reasons.push('savings_not_usual')
  if (p.repayment > balance.loan_principal + balance.interest_now) reasons.push('repayment_above_loan_plus_interest')
  if ([p.savings, p.repayment, p.fine].some((v) => v % 10)) reasons.push('not_multiple_of_10')
  if ([p.savings, p.repayment, p.fine].some((v) => v > MAX_AMOUNT)) reasons.push('above_max')
  return reasons
}

const blank = (result: string, transcript = ''): Understood => ({
  result, savings: null, repayment: null, fine: null, voluntary: null, other: null, total: null, answer: null,
  confidence: null, candidates: [], line: null, warnings: [], unusual: [], transcript,
})
const joined = (lines: Line[]): Line => ({ speak: lines.map((l) => l.speak).join(' '), show: lines.map((l) => l.show).join(' ') })

/** What was heard, made into her turn by the group's rules and read back (amounts_answer). */
export function amountsAnswer(r: AmountsResult, name: Name, balance: TurnBalance, rules: TurnRules): Understood {
  const out: Understood = { ...blank(r.kind, r.transcript), savings: r.savings, repayment: r.repayment, fine: r.fine,
    voluntary: r.voluntary, other: r.other, total: r.total, warnings: [...r.warnings] }
  const other = r.other ? say('rb_other_separately', { amount: r.other }) : null
  const turnAmounts = isValid(r) && (r.kind === 'only_total' || [r.savings, r.repayment, r.fine, r.voluntary].some(Boolean))

  if (r.kind === 'too_noisy') out.line = say('too_noisy')
  else if (r.kind === 'two_speakers') out.line = say('one_at_a_time')
  else if (isValid(r) && !turnAmounts) {                // only another receipt (a fee): not her turn
    out.result = 'other_receipt'
    out.total = null
    out.line = other
  } else if (r.kind === 'only_total' || r.kind === 'clear') {
    let payment: Payment, moved: string[]
    if (r.kind === 'only_total') {
      payment = paymentFromTotal(r.total!, balance, rules)
      moved = []
      out.warnings.push('split_by_rule')
    } else {
      if (r.voluntary) out.warnings.push('voluntary_in_savings')
      if (r.other) out.warnings.push('other_receipt_separate')
      ;[payment, moved] = normalisePayment({ savings: (r.savings ?? 0) + (r.voluntary ?? 0), repayment: r.repayment ?? 0, fine: r.fine ?? 0 }, balance)
    }
    out.result = 'clear'
    out.savings = payment.savings || null
    out.repayment = payment.repayment || null
    out.fine = payment.fine || null
    out.total = total(payment)
    out.unusual = [...moved, ...unusualReasons(payment, balance, rules)]
    const explain = moved.map((m) => say(`explain_${m}`, { name }))
    const voluntary = r.voluntary && out.savings && r.voluntary <= out.savings ? r.voluntary : null
    let rb = readBack(name, out.savings, out.repayment, out.fine, voluntary)
    if (out.unusual.some((u) => !moved.includes(u))) {
      out.result = 'unusual'
      let heard = heardAmounts(out.savings, out.repayment, out.fine)
      const unusual = say('unusual')
      if (voluntary) {
        const note = say('rb_voluntary_note', { amount: voluntary })
        heard = { speak: `${heard.speak}। ${note.speak}`, show: `${heard.show}. ${note.show}` }
      }
      rb = { speak: `${heard.speak}। ${unusual.speak}`, show: `${heard.show}. ${unusual.show}` }
    }
    out.line = joined([...explain, ...(other ? [other] : []), rb])
  } else if (Object.keys(amountsOf(r)).length) {     // unclear, with a guess
    out.line = say('maybe_heard', { heard: heardAmounts(r.savings, r.repayment, r.fine) })
  } else out.line = say('too_noisy')
  return out
}

export interface UnderstandContext {
  /** The members, as the parser sees them (personOf): to match names and spot two speakers. */
  directory: NameIndex
  /** For amounts: whose turn, her loan, the rules. */
  turn?: { name: Name; balance: TurnBalance; rules: TurnRules }
  /** For intent: what the app waited for. */
  waitingFor?: WaitingFor
}

function firstAnswer<T>(alts: Alternative[], parse: (text: string) => T | null): [T | null, string] {
  for (const alt of alts) {
    const answer = parse(alt.text)
    if (answer !== null) return [answer, alt.text]
  }
  return [null, alts[0]?.text ?? '']
}

/** parseLocal: the parser the app waits for, over the recogniser's guesses. */
export function understandLocal(expect: Expect, alternatives: Alternative[], ctx: UnderstandContext): Understood {
  const alts = alternatives.filter((a) => a.text !== undefined)
  let out: Understood
  if (expect === 'amounts') {
    if (!ctx.turn) throw new Error('understanding amounts needs her turn')
    const aliases = ctx.directory.people.map((p) => [p.name_devanagari, p.name_roman, ...p.aliases])
    out = amountsAnswer(parseBest(alts, aliases), ctx.turn.name, ctx.turn.balance, ctx.turn.rules)
  } else if (expect === 'intent') {
    const [answer, text] = firstAnswer(alts, (t) => classifyIntent(t, ctx.waitingFor ?? null))
    out = { ...blank(answer ? 'ok' : 'unclear', text), answer }
  } else if (expect === 'member') {
    const matches = alts.map((a) => matchMember(a.text, ctx.directory))
    const found = matches.find((m) => m.member)
    if (found?.member) {
      const p = found.member
      out = { ...blank('ok', found.heard), answer: p.id, confidence: found.confidence,
        line: say('voice_member_heard', { name: [p.name_devanagari, p.name_roman] }) }
    } else {
      out = { ...blank('unclear', alts[0]?.text ?? ''), confidence: Math.max(0, ...matches.map((m) => m.confidence)) }
      const torn = matches.find((m) => m.candidates.length)
      if (torn) {
        const [a, b] = torn.candidates
        out.candidates = [a.id, b.id]
        out.line = say('voice_which_member', { first: { speak: a.name_devanagari, show: a.name_roman },
          second: { speak: b.name_devanagari, show: b.name_roman } })
      } else out.line = say('voice_who_again')
    }
  } else if (expect === 'yes_no') {
    const [answer, text] = firstAnswer(alts, yesNo)
    out = { ...blank(answer ?? 'unclear', text), answer }
  } else if (expect === 'field') {
    const [answer, text] = firstAnswer(alts, whichField)
    out = { ...blank(answer ? 'ok' : 'unclear', text), answer, line: say(answer ? 'say_correct_amount' : 'which_wrong') }
  } else if (expect === 'one_amount' || expect === 'cash_count') {
    const [answer, text] = firstAnswer(alts, expect === 'one_amount' ? (t) => oneAmount(t) : cashCount)
    out = { ...blank(answer !== null ? 'ok' : 'unclear', text), answer, line: answer !== null ? null : say('too_noisy') }
  } else if (expect === 'notes_action') {
    const [answer, text] = firstAnswer(alts, notesAction)
    out = { ...blank(answer ? 'ok' : 'unclear', text), answer, line: answer ? null : say('notes_remove_or_correct') }
  } else {   // balance_question: the balance line itself is spoken by the store, only to her
    const [answer, text] = firstAnswer(alts, balanceQuestion)
    out = { ...blank(answer ? 'ok' : 'unclear', text), answer }
  }
  if (!alts.length) { out.result = 'too_noisy'; out.line = say('too_noisy') }
  return out
}
