// One member's turn as a pure reducer: (state, event) -> state. No browser code, so it is fully testable.
// The state carries the next `effect` (speak, listen, call the store); useMeetingFlow runs it and
// reports back with an event stamped with the effect's `seq`, so stale replies are ignored.
// The turn has its own id on the server (/meetings/{id}/turns): it opens with what she owes today,
// spoken to her only, and every amount, "haan" and correction is recorded against it.
import type { Alternative, Amounts, Expect, Field, Id, Line, Phrases, Source, Transaction, Turn, Understood } from '../store/types'
import { LISTEN_MS, MAX_TRIES, NOISY_TO_KEYPAD, type Mode, type Outcome, type Status } from './states'

export type Effect =
  | { kind: 'none' }
  | { kind: 'speak'; line: Line; chime?: 'ok' | 'error'; then: 'listen' | 'finish' | 'wait' }
  | { kind: 'listen'; expect: Expect; timeoutMs: number }
  | { kind: 'begin' }
  | { kind: 'understand'; expect: Expect; alternatives: Alternative[]; source: Source }
  | { kind: 'record'; turnId: Id; amounts: Amounts; source: Source; transcript: string; alternatives: Alternative[] }
  | { kind: 'confirm'; turnId: Id; said: string }
  | { kind: 'correct'; turnId: Id; field: Field; amount: number }
  | { kind: 'finish'; outcome: Outcome }

export interface TurnState {
  seq: number
  effect: Effect
  mode: Mode
  status: Status
  expect: Expect | null
  question: Line | null      // the last question asked, to repeat it
  line: Line | null          // what is on screen in large text
  heard: string              // the last transcript
  tries: number              // failed tries this turn
  noisy: number              // too noisy / silent in a row
  guess: Amounts | null      // amounts waiting for "haan" before becoming an entry
  turnId: Id | null          // the turn on the server, once it has opened
  pending: Transaction | null
  field: Field | null
  source: Source
  alternatives: Alternative[]
  outcome: Outcome | null
  error: string | null
  name: [string, string]     // [Devanagari, Roman]
  phrases: Phrases
}

export type TurnEvent =
  | { type: 'START'; name: [string, string]; phrases: Phrases }
  | { type: 'SPOKEN'; seq: number }
  | { type: 'TURN_READY'; seq: number; turn: Turn }
  | { type: 'HEARD'; seq: number; alternatives: Alternative[]; source: Source }
  | { type: 'SILENCE'; seq: number }
  | { type: 'LISTEN_FAILED'; seq: number; error: string }
  | { type: 'UNDERSTOOD'; seq: number; out: Understood }
  | { type: 'TX_READY'; seq: number; tx: Transaction }
  | { type: 'CONFIRMED'; seq: number; line: Line }
  | { type: 'API_ERROR'; seq: number; message: string; line: Line | null }
  | { type: 'TYPED'; text: string }          // "Try without mic": a typed sentence instead of speech
  | { type: 'TAP_YES' }
  | { type: 'TAP_NO' }
  | { type: 'TAP_FIELD'; field: Field }
  | { type: 'LISTEN_AGAIN' }
  | { type: 'OPEN_KEYPAD' }
  | { type: 'KEYPAD_SUBMIT'; amounts: Amounts }
  | { type: 'CANCEL' }
  | { type: 'SKIP' }

const EMPTY_LINE: Line = { speak: '', show: '' }

export function initialTurn(): TurnState {
  return {
    seq: 0, effect: { kind: 'none' }, mode: 'ask', status: 'waiting', expect: null, question: null,
    line: null, heard: '', tries: 0, noisy: 0, guess: null, turnId: null, pending: null, field: null,
    source: 'browser', alternatives: [], outcome: null, error: null, name: ['', ''], phrases: {},
  }
}

/** A fixed phrase from phrases_hi.json, with {name} filled in. */
export function phrase(phrases: Phrases, key: string, name?: [string, string]): Line {
  const p = phrases[key] ?? EMPTY_LINE
  if (!name) return p
  return { speak: p.speak.replaceAll('{name}', name[0]), show: p.show.replaceAll('{name}', name[1]) }
}

function next(s: TurnState, effect: Effect, patch: Partial<TurnState> = {}): TurnState {
  return { ...s, ...patch, effect, seq: s.seq + 1 }
}

/** Speak a question, then open the mic for `expect`. */
function ask(s: TurnState, line: Line, expect: Expect, patch: Partial<TurnState> = {}): TurnState {
  return next(s, { kind: 'speak', line, then: 'listen' },
    { status: 'speaking', expect, question: line, line, error: null, ...patch })
}

function waitForTap(s: TurnState, patch: Partial<TurnState> = {}): TurnState {
  return next(s, { kind: 'none' }, { status: 'waiting', ...patch })
}

/** One failed try. Three in a turn: give up (tile turns yellow). Two noisy in a row: keypad. */
function fail(s: TurnState, line: Line, opts: { noisy?: boolean; mode?: Mode; expect?: Expect } = {}): TurnState {
  const tries = s.tries + 1
  const noisy = opts.noisy ? s.noisy + 1 : 0
  if (tries >= MAX_TRIES) {
    return next(s, { kind: 'finish', outcome: 'recheck' },
      { tries, noisy, status: 'finished', outcome: 'recheck', line: { speak: '', show: 'Teen baar samajh nahi aaya. Baad mein dobara poochhiye.' } })
  }
  const mode = opts.mode ?? s.mode
  const expect = opts.expect ?? s.expect ?? 'amounts'
  if (noisy >= NOISY_TO_KEYPAD && (expect === 'amounts' || expect === 'one_amount')) {
    return waitForTap(s, { tries, noisy, mode: 'keypad', line })
  }
  return ask(s, line, expect, { tries, noisy, mode })
}

function amountsOf(out: Understood): Amounts {
  const a: Amounts = {}
  if (out.savings != null) a.savings = out.savings
  if (out.repayment != null) a.repayment = out.repayment
  if (out.fine != null) a.fine = out.fine
  return a
}

function record(s: TurnState, amounts: Amounts, source: Source, transcript: string, alternatives: Alternative[]): TurnState {
  if (!s.turnId) return s
  return next(s, { kind: 'record', turnId: s.turnId, amounts, source, transcript, alternatives },
    { status: 'thinking', guess: null })
}

function create(s: TurnState, amounts: Amounts, source: Source): TurnState {
  return record(s, amounts, source, s.heard, s.alternatives)
}

/** Her turn opens on the server: her dues are read to her, then she is asked. */
function begin(s: TurnState): TurnState {
  return next(s, { kind: 'begin' }, { status: 'thinking', mode: 'ask', expect: null, error: null })
}

/** Two lines spoken as one. */
function joined(a: Line, b: Line): Line {
  return { speak: [a.speak, b.speak].filter(Boolean).join(' '), show: [a.show, b.show].filter(Boolean).join(' ') }
}

function onAnswer(s: TurnState, out: Understood): TurnState {
  const p = (key: string) => phrase(s.phrases, key, s.name)
  switch (s.mode) {
    case 'ask': {
      switch (out.result) {
        case 'clear':
          return create(s, amountsOf(out), s.source)
        case 'unusual':
          return ask(s, out.line ?? p('unusual'), 'yes_no', { mode: 'confirm_guess', guess: amountsOf(out) })
        case 'only_total':
          return fail(s, out.line ?? p('ask_split'), { expect: 'amounts' })
        case 'two_speakers':
          return fail(s, out.line ?? p('one_at_a_time'), { expect: 'amounts' })
        case 'unclear':
          if (Object.keys(amountsOf(out)).length && out.line) {
            return ask(s, out.line, 'yes_no', { mode: 'confirm_guess', guess: amountsOf(out) })
          }
          return fail(s, out.line ?? p('too_noisy'), { noisy: true, expect: 'amounts' })
        default: // too_noisy
          return fail(s, out.line ?? p('too_noisy'), { noisy: true, expect: 'amounts' })
      }
    }
    case 'confirm_guess':
      if (out.answer === 'yes' && s.guess) return create(s, s.guess, s.source)
      if (out.answer === 'no') return fail(s, p('ask_amount'), { mode: 'ask', expect: 'amounts' })
      return fail(s, s.question ?? p('unusual'))
    case 'readback':
      if (out.answer === 'yes' && s.pending && s.turnId) {
        return next(s, { kind: 'confirm', turnId: s.turnId, said: s.heard }, { status: 'thinking' })
      }
      if (out.answer === 'no') return ask(s, p('which_wrong'), 'field', { mode: 'which_field' })
      return fail(s, s.question ?? p('which_wrong'))
    case 'which_field':
      if (out.answer === 'savings' || out.answer === 'repayment' || out.answer === 'fine') {
        return ask(s, out.line ?? p('say_correct_amount'), 'one_amount', { mode: 'correct_amount', field: out.answer })
      }
      return fail(s, p('which_wrong'))
    case 'correct_amount':
      if (typeof out.answer === 'number' && s.pending && s.field && s.turnId) {
        return next(s, { kind: 'correct', turnId: s.turnId, field: s.field, amount: out.answer }, { status: 'thinking' })
      }
      return fail(s, p('say_correct_amount'), { noisy: true })
    default:
      return s
  }
}

function yesNo(answer: 'yes' | 'no'): Understood {
  return { result: answer, answer, savings: null, repayment: null, fine: null, total: null,
    line: null, warnings: [], unusual: [], transcript: answer }
}

export function reduce(s: TurnState, e: TurnEvent): TurnState {
  // Replies to an effect that is no longer current (e.g. the user tapped meanwhile) are ignored.
  if ('seq' in e && e.seq !== s.seq) return s
  if (s.status === 'finished' && e.type !== 'START') return s

  switch (e.type) {
    case 'START':
      return begin({ ...initialTurn(), seq: s.seq, name: e.name, phrases: e.phrases })
    case 'TURN_READY':
      return ask(s, joined(e.turn.dues.line, phrase(s.phrases, 'ask_amount', s.name)), 'amounts', { turnId: e.turn.id })
    case 'SPOKEN': {
      if (s.effect.kind !== 'speak') return s
      if (s.effect.then === 'listen' && s.expect) {
        return next(s, { kind: 'listen', expect: s.expect, timeoutMs: LISTEN_MS[s.expect] }, { status: 'listening' })
      }
      if (s.effect.then === 'finish') {
        return next(s, { kind: 'finish', outcome: s.outcome ?? 'saved' }, { status: 'finished' })
      }
      return waitForTap(s)
    }
    case 'HEARD': {
      const alternatives = e.alternatives.filter((a) => a.text.trim())
      if (!alternatives.length) return fail(s, phrase(s.phrases, 'too_noisy'), { noisy: true })
      return next(s, { kind: 'understand', expect: s.expect ?? 'amounts', alternatives, source: e.source },
        { status: 'thinking', heard: alternatives[0].text, alternatives, source: e.source })
    }
    case 'TYPED': {
      if (!e.text.trim() || !s.turnId || s.status === 'speaking' || s.status === 'thinking') return s
      const expect = s.mode === 'keypad' ? 'amounts' : (s.expect ?? 'amounts')
      const mode = s.mode === 'keypad' ? 'ask' : s.mode
      const alternatives = [{ text: e.text.trim(), confidence: 0 }]
      return next(s, { kind: 'understand', expect, alternatives, source: 'keypad' },
        { status: 'thinking', heard: e.text.trim(), alternatives, source: 'keypad', mode, expect })
    }
    case 'SILENCE':
      return fail(s, phrase(s.phrases, 'silence'), { noisy: true })
    case 'LISTEN_FAILED': {
      // The mic can't be used (no permission, wrong browser, network): carry on with taps and the keypad.
      // 'no-mic' is already explained on the banner, so no extra error text for it.
      const message = e.error === 'no-mic' ? null : `Mic nahi chal raha (${e.error}). Neeche ke button ya keypad use kijiye.`
      if (s.expect === 'amounts' || s.expect === 'one_amount') {
        return waitForTap(s, { mode: 'keypad', error: message })
      }
      return waitForTap(s, { error: message })
    }
    case 'UNDERSTOOD':
      return onAnswer(s, e.out)
    case 'TAP_YES':
    case 'TAP_NO':
      // A tap is not words she said: nothing is sent as `said`.
      if (s.expect !== 'yes_no' || s.status === 'thinking') return s
      return onAnswer({ ...s, heard: '' }, yesNo(e.type === 'TAP_YES' ? 'yes' : 'no'))
    case 'TAP_FIELD':
      if (s.mode !== 'which_field') return s
      return ask(s, phrase(s.phrases, 'say_correct_amount'), 'one_amount', { mode: 'correct_amount', field: e.field })
    case 'TX_READY':
      return ask(s, e.tx.read_back, 'yes_no', { mode: 'readback', pending: e.tx, noisy: 0, field: null })
    case 'CONFIRMED':
      return next(s, { kind: 'speak', line: e.line, chime: 'ok', then: 'finish' },
        { mode: 'done', status: 'speaking', line: e.line, outcome: 'saved', expect: null })
    case 'API_ERROR':
      if (e.line) {
        return next(s, { kind: 'speak', line: e.line, chime: 'error', then: 'wait' },
          { status: 'speaking', line: e.line, error: e.message })
      }
      return waitForTap(s, { error: e.message })
    case 'LISTEN_AGAIN':
      if (s.status === 'speaking' || s.status === 'thinking') return s
      if (!s.turnId) return begin(s)                       // the turn could not open: try again
      if (!s.expect) return s
      return next(s, { kind: 'listen', expect: s.expect, timeoutMs: LISTEN_MS[s.expect] },
        { status: 'listening', error: null, mode: s.mode === 'keypad' ? 'ask' : s.mode })
    case 'OPEN_KEYPAD':
      if (!s.turnId) return s
      return waitForTap(s, { mode: 'keypad', expect: 'amounts' })
    case 'KEYPAD_SUBMIT':
      if (!Object.values(e.amounts).some((v) => (v ?? 0) > 0)) return s
      return record({ ...s, source: 'keypad', heard: '' }, e.amounts, 'keypad', '', [])
    case 'CANCEL':
      return next(s, { kind: 'finish', outcome: 'cancelled' }, { status: 'finished', outcome: 'cancelled' })
    case 'SKIP':
      return next(s, { kind: 'finish', outcome: 'recheck' }, { status: 'finished', outcome: 'recheck' })
    default:
      return s
  }
}
