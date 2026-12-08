import { describe, expect, it } from 'vitest'
import type { Phrases, Transaction, Understood } from '../api/types'
import { initialTurn, reduce, type TurnEvent, type TurnState } from './machine'

const phrases: Phrases = {
  ask_amount: { speak: '{name} जी, आज कितना जमा कर रही हैं?', show: '{name} ji, aaj kitna jama kar rahi hain?' },
  ask_split: { speak: 'इसमें कितना बचत और कितना किस्त?', show: 'Ismein kitna bachat aur kitna kisht?' },
  too_noisy: { speak: 'आवाज़ साफ़ नहीं आई', show: 'Awaaz saaf nahi aayi' },
  silence: { speak: 'बोलिए, या माइक दोबारा दबाइए।', show: 'Boliye' },
  which_wrong: { speak: 'कौन सी रकम गलत है?', show: 'Kaun si rakam galat hai?' },
  say_correct_amount: { speak: 'सही रकम बोलिए।', show: 'Sahi rakam boliye.' },
  unusual: { speak: 'यह रकम आम से अलग है, सही है?', show: 'Yeh rakam aam se alag hai' },
  one_at_a_time: { speak: 'एक-एक करके बोलिए।', show: 'Ek-ek karke boliye.' },
}

const understood = (o: Partial<Understood>): Understood => ({
  result: 'clear', savings: null, repayment: null, fine: null, total: null, answer: null,
  line: null, warnings: [], unusual: [], transcript: '', ...o,
})

const tx = (id: string, repayment: number): Transaction => ({
  id, meeting_id: 'MEETING1', member_id: 'SUNITA1', status: 'pending', savings: 100, repayment, fine: 0,
  total: 100 + repayment, entries: [], split: null, unusual: [], shortfall_line: null,
  read_back: { speak: `सुनीता जी, बचत सौ रुपये, किस्त ${repayment}। सही है?`, show: 'Sunita ji ... Sahi hai?' },
})

/** Apply events, stamping effect replies with the current seq like useMeetingFlow does. */
function run(...events: Array<TurnEvent | ((s: TurnState) => TurnEvent)>): TurnState {
  return events.reduce<TurnState>((s, e) => reduce(s, typeof e === 'function' ? e(s) : e), initialTurn())
}
const start: TurnEvent = { type: 'START', name: ['सुनीता', 'Sunita'], phrases }
const spoken = (s: TurnState): TurnEvent => ({ type: 'SPOKEN', seq: s.seq })
const heard = (text: string) => (s: TurnState): TurnEvent =>
  ({ type: 'HEARD', seq: s.seq, alternatives: [{ text, confidence: 0.9 }], source: 'browser' })
const answer = (o: Partial<Understood>) => (s: TurnState): TurnEvent => ({ type: 'UNDERSTOOD', seq: s.seq, out: understood(o) })
const ready = (t: Transaction) => (s: TurnState): TurnEvent => ({ type: 'TX_READY', seq: s.seq, tx: t })
const silence = (s: TurnState): TurnEvent => ({ type: 'SILENCE', seq: s.seq })

describe('one member turn', () => {
  it('asks first, with her name, and never listens while speaking', () => {
    const s = run(start)
    expect(s.effect).toMatchObject({ kind: 'speak', then: 'listen' })
    expect(s.line?.speak).toBe('सुनीता जी, आज कितना जमा कर रही हैं?')
    expect(s.status).toBe('speaking')
    const listening = run(start, spoken)
    expect(listening.effect).toEqual({ kind: 'listen', expect: 'amounts', timeoutMs: 8000 })
  })

  it('happy path: amounts -> pending -> read-back -> haan -> confirm -> saved', () => {
    let s = run(start, spoken, heard('सौ बचत पाँच सौ किस्त'))
    expect(s.effect).toMatchObject({ kind: 'understand', expect: 'amounts' })
    s = run(start, spoken, heard('x'), answer({ result: 'clear', savings: 100, repayment: 500 }))
    expect(s.effect).toMatchObject({ kind: 'create', amounts: { savings: 100, repayment: 500 }, source: 'browser' })
    s = reduce(s, ready(tx('TX7', 500))(s))
    expect(s.mode).toBe('readback')
    expect(s.effect).toMatchObject({ kind: 'speak', line: tx('TX7', 500).read_back, then: 'listen' })
    s = reduce(s, spoken(s))
    expect(s.effect).toEqual({ kind: 'listen', expect: 'yes_no', timeoutMs: 5000 })
    s = reduce(s, answer({ result: 'yes', answer: 'yes' })(s))
    expect(s.effect).toEqual({ kind: 'confirm', id: 'TX7' })
    s = reduce(s, { type: 'CONFIRMED', seq: s.seq, line: { speak: 'दर्ज हो गया।', show: 'Darj ho gaya.' } })
    expect(s.effect).toMatchObject({ kind: 'speak', chime: 'ok', then: 'finish' })
    s = reduce(s, spoken(s))
    expect(s.effect).toEqual({ kind: 'finish', outcome: 'saved' })
  })

  it('"nahi" loop: which amount, the right amount, then a new read-back', () => {
    let s = run(start, spoken, heard('x'), answer({ savings: 100, repayment: 500 }), ready(tx('TX7', 500)), spoken,
      answer({ result: 'no', answer: 'no' }))
    expect(s.mode).toBe('which_field')
    expect(s.line?.speak).toBe('कौन सी रकम गलत है?')
    s = run(start, spoken, heard('x'), answer({ savings: 100, repayment: 500 }), ready(tx('TX7', 500)), spoken,
      answer({ result: 'no', answer: 'no' }), spoken, answer({ result: 'ok', answer: 'repayment', line: phrases.say_correct_amount }))
    expect(s.mode).toBe('correct_amount')
    s = reduce(s, spoken(s))
    s = reduce(s, answer({ result: 'ok', answer: 400 })(s))
    expect(s.effect).toEqual({ kind: 'correct', id: 'TX7', field: 'repayment', amount: 400 })
    s = reduce(s, ready(tx('TX9', 400))(s))
    expect(s.mode).toBe('readback')
    expect(s.pending?.id).toBe('TX9')
  })

  it('two noisy tries in a row open the keypad', () => {
    const s = run(start, spoken, answer({ result: 'too_noisy' }), spoken, answer({ result: 'too_noisy' }))
    expect(s.mode).toBe('keypad')
    expect(s.effect).toEqual({ kind: 'none' })
    const typed = reduce(s, { type: 'KEYPAD_SUBMIT', amounts: { savings: 100, repayment: 500 } })
    expect(typed.effect).toMatchObject({ kind: 'create', source: 'keypad' })
  })

  it('silence asks again with the silence line and counts as a try', () => {
    const s = run(start, spoken, silence)
    expect(s.line?.show).toBe('Boliye')
    expect(s.tries).toBe(1)
    expect(s.effect).toMatchObject({ kind: 'speak', then: 'listen' })
  })

  it('three failed tries give up: the tile turns yellow', () => {
    const s = run(start, spoken, answer({ result: 'two_speakers' }), spoken,
      answer({ result: 'only_total', total: 500 }), spoken, answer({ result: 'two_speakers' }))
    expect(s.effect).toEqual({ kind: 'finish', outcome: 'recheck' })
  })

  it('only a total asks how it splits', () => {
    const s = run(start, spoken, answer({ result: 'only_total', total: 600, line: phrases.ask_split }))
    expect(s.line).toEqual(phrases.ask_split)
    expect(s.expect).toBe('amounts')
  })

  it('unusual amount asks first, then saves on yes', () => {
    let s = run(start, spoken, answer({ result: 'unusual', savings: 250, repayment: 150, line: phrases.unusual }))
    expect(s.mode).toBe('confirm_guess')
    expect(s.expect).toBe('yes_no')
    s = reduce(s, { type: 'TAP_YES' })
    expect(s.effect).toMatchObject({ kind: 'create', amounts: { savings: 250, repayment: 150 } })
  })

  it('ignores a late reply from an effect that is no longer current', () => {
    const s = run(start, spoken)
    const stale = reduce(s, { type: 'SILENCE', seq: s.seq - 1 })
    expect(stale).toBe(s)
  })

  it('a mic that cannot work falls back to the keypad', () => {
    const s = run(start, spoken, (st) => ({ type: 'LISTEN_FAILED', seq: st.seq, error: 'not-allowed' }))
    expect(s.mode).toBe('keypad')
    expect(s.error).toContain('not-allowed')
  })

  it('typed sentence (Try without mic) goes through the same understanding', () => {
    const s = run(start, spoken, { type: 'TYPED', text: 'सौ बचत' })
    expect(s.effect).toMatchObject({ kind: 'understand', alternatives: [{ text: 'सौ बचत', confidence: 0 }] })
  })
})
