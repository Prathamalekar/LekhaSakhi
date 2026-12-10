import { describe, expect, it } from 'vitest'
import type { Phrases, Transaction, Turn, Understood } from '../store/types'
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
const dues = { speak: 'सुनीता जी, बचत सौ रुपये, कुल सौ रुपये', show: 'Sunita ji, bachat 100, kul 100' }
const turn: Turn = {
  id: 'TURN1', meeting_id: 'MEETING1', member_id: 'SUNITA1', status: 'active', paid_by_member_id: null,
  dues: { member_id: 'SUNITA1', savings: 100, voluntary: 0, interest: 0, instalment: 0, fines: 0, arrears: 0,
    total: 100, paid: {}, left: 100, line: dues },
}
/** The server opened her turn (POST /meetings/{id}/turns). */
const opened = (s: TurnState): TurnEvent => ({ type: 'TURN_READY', seq: s.seq, turn })
const spoken = (s: TurnState): TurnEvent => ({ type: 'SPOKEN', seq: s.seq })
const heard = (text: string) => (s: TurnState): TurnEvent =>
  ({ type: 'HEARD', seq: s.seq, alternatives: [{ text, confidence: 0.9 }], source: 'browser' })
const answer = (o: Partial<Understood>) => (s: TurnState): TurnEvent => ({ type: 'UNDERSTOOD', seq: s.seq, out: understood(o) })
const ready = (t: Transaction) => (s: TurnState): TurnEvent => ({ type: 'TX_READY', seq: s.seq, tx: t })
const silence = (s: TurnState): TurnEvent => ({ type: 'SILENCE', seq: s.seq })

describe('one member turn', () => {
  it('opens her turn on the server first, then says her dues and asks, never listening while speaking', () => {
    const begun = run(start)
    expect(begun.effect).toEqual({ kind: 'begin' })
    expect(begun.status).toBe('thinking')
    const s = run(start, opened)
    expect(s.turnId).toBe('TURN1')
    expect(s.effect).toMatchObject({ kind: 'speak', then: 'listen' })
    expect(s.line?.speak).toBe('सुनीता जी, बचत सौ रुपये, कुल सौ रुपये सुनीता जी, आज कितना जमा कर रही हैं?')
    expect(s.line?.show).toBe('Sunita ji, bachat 100, kul 100 Sunita ji, aaj kitna jama kar rahi hain?')
    expect(s.status).toBe('speaking')
    const listening = run(start, opened, spoken)
    expect(listening.effect).toEqual({ kind: 'listen', expect: 'amounts', timeoutMs: 8000 })
  })

  it('happy path: amounts -> pending -> read-back -> haan -> confirm -> saved', () => {
    let s = run(start, opened, spoken, heard('सौ बचत पाँच सौ किस्त'))
    expect(s.effect).toMatchObject({ kind: 'understand', expect: 'amounts' })
    s = run(start, opened, spoken, heard('x'), answer({ result: 'clear', savings: 100, repayment: 500 }))
    expect(s.effect).toMatchObject({ kind: 'record', turnId: 'TURN1', amounts: { savings: 100, repayment: 500 }, source: 'browser', transcript: 'x' })
    s = reduce(s, ready(tx('TX7', 500))(s))
    expect(s.mode).toBe('readback')
    expect(s.effect).toMatchObject({ kind: 'speak', line: tx('TX7', 500).read_back, then: 'listen' })
    s = reduce(s, spoken(s))
    expect(s.effect).toEqual({ kind: 'listen', expect: 'yes_no', timeoutMs: 5000 })
    s = reduce(s, heard('हाँ')(s))
    s = reduce(s, answer({ result: 'yes', answer: 'yes' })(s))
    expect(s.effect).toEqual({ kind: 'confirm', turnId: 'TURN1', said: 'हाँ' })
    s = reduce(s, { type: 'CONFIRMED', seq: s.seq, line: { speak: 'दर्ज हो गया।', show: 'Darj ho gaya.' } })
    expect(s.effect).toMatchObject({ kind: 'speak', chime: 'ok', then: 'finish' })
    s = reduce(s, spoken(s))
    expect(s.effect).toEqual({ kind: 'finish', outcome: 'saved' })
  })

  it('"nahi" loop: which amount, the right amount, then a new read-back', () => {
    let s = run(start, opened, spoken, heard('x'), answer({ savings: 100, repayment: 500 }), ready(tx('TX7', 500)), spoken,
      answer({ result: 'no', answer: 'no' }))
    expect(s.mode).toBe('which_field')
    expect(s.line?.speak).toBe('कौन सी रकम गलत है?')
    s = run(start, opened, spoken, heard('x'), answer({ savings: 100, repayment: 500 }), ready(tx('TX7', 500)), spoken,
      answer({ result: 'no', answer: 'no' }), spoken, answer({ result: 'ok', answer: 'repayment', line: phrases.say_correct_amount }))
    expect(s.mode).toBe('correct_amount')
    s = reduce(s, spoken(s))
    s = reduce(s, answer({ result: 'ok', answer: 400 })(s))
    expect(s.effect).toEqual({ kind: 'correct', turnId: 'TURN1', field: 'repayment', amount: 400 })
    s = reduce(s, ready(tx('TX9', 400))(s))
    expect(s.mode).toBe('readback')
    expect(s.pending?.id).toBe('TX9')
  })

  it('two noisy tries in a row open the keypad', () => {
    const s = run(start, opened, spoken, answer({ result: 'too_noisy' }), spoken, answer({ result: 'too_noisy' }))
    expect(s.mode).toBe('keypad')
    expect(s.effect).toEqual({ kind: 'none' })
    const typed = reduce(s, { type: 'KEYPAD_SUBMIT', amounts: { savings: 100, repayment: 500 } })
    expect(typed.effect).toMatchObject({ kind: 'record', turnId: 'TURN1', source: 'keypad', transcript: '' })
  })

  it('silence asks again with the silence line and counts as a try', () => {
    const s = run(start, opened, spoken, silence)
    expect(s.line?.show).toBe('Boliye')
    expect(s.tries).toBe(1)
    expect(s.effect).toMatchObject({ kind: 'speak', then: 'listen' })
  })

  it('three failed tries give up: the tile turns yellow', () => {
    const s = run(start, opened, spoken, answer({ result: 'two_speakers' }), spoken,
      answer({ result: 'only_total', total: 500 }), spoken, answer({ result: 'two_speakers' }))
    expect(s.effect).toEqual({ kind: 'finish', outcome: 'recheck' })
  })

  it('only a total asks how it splits', () => {
    const s = run(start, opened, spoken, answer({ result: 'only_total', total: 600, line: phrases.ask_split }))
    expect(s.line).toEqual(phrases.ask_split)
    expect(s.expect).toBe('amounts')
  })

  it('unusual amount asks first, then saves on yes', () => {
    let s = run(start, opened, spoken, answer({ result: 'unusual', savings: 250, repayment: 150, line: phrases.unusual }))
    expect(s.mode).toBe('confirm_guess')
    expect(s.expect).toBe('yes_no')
    s = reduce(s, { type: 'TAP_YES' })
    expect(s.effect).toMatchObject({ kind: 'record', amounts: { savings: 250, repayment: 150 } })
  })

  it('a tapped "haan" sends no words as said', () => {
    let s = run(start, opened, spoken, heard('सौ'), answer({ savings: 100 }), ready(tx('TX7', 0)), spoken)
    s = reduce(s, { type: 'TAP_YES' })
    expect(s.effect).toEqual({ kind: 'confirm', turnId: 'TURN1', said: '' })
  })

  it('a turn that could not open says why, and tries again on the mic button', () => {
    let s = run(start)
    s = reduce(s, { type: 'API_ERROR', seq: s.seq, message: 'Woh aaj haazir nahi hain.', line: null })
    expect(s.error).toBe('Woh aaj haazir nahi hain.')
    expect(reduce(s, { type: 'OPEN_KEYPAD' })).toBe(s)                  // nothing to record against
    expect(reduce(s, { type: 'TYPED', text: 'सौ' })).toBe(s)
    s = reduce(s, { type: 'LISTEN_AGAIN' })
    expect(s.effect).toEqual({ kind: 'begin' })
  })

  it('ignores a late reply from an effect that is no longer current', () => {
    const s = run(start, opened, spoken)
    const stale = reduce(s, { type: 'SILENCE', seq: s.seq - 1 })
    expect(stale).toBe(s)
  })

  it('a mic that cannot work falls back to the keypad', () => {
    const s = run(start, opened, spoken, (st) => ({ type: 'LISTEN_FAILED', seq: st.seq, error: 'not-allowed' }))
    expect(s.mode).toBe('keypad')
    expect(s.error).toContain('not-allowed')
  })

  it('typed sentence (Try without mic) goes through the same understanding', () => {
    const s = run(start, opened, spoken, { type: 'TYPED', text: 'सौ बचत' })
    expect(s.effect).toMatchObject({ kind: 'understand', alternatives: [{ text: 'सौ बचत', confidence: 0 }] })
  })
})
