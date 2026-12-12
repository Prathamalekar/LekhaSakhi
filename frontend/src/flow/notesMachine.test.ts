import { describe, expect, it } from 'vitest'
import type { Phrases, Readback, Understood } from '../store/types'
import { initialNotes, reduceNotes, type NotesEvent, type NotesState } from './notesMachine'

const phrases: Phrases = {
  notes_which_item: { speak: 'कौन सी बात गलत है? नंबर बोलिए।', show: 'Kaun si baat?' },
  notes_remove_or_correct: { speak: 'हटा दें या सही करें?', show: 'Hata dein ya sahi karein?' },
  notes_say_correct: { speak: 'सही बात बोलिए।', show: 'Sahi baat boliye.' },
  notes_kept_draft: { speak: 'नोट्स ड्राफ़्ट में रखे गए।', show: 'Draft' },
}

const script: Readback = {
  version: 1, status: 'draft', drafted_by: 'fake',
  intro: { speak: 'नोट्स सुनिए', show: 'Notes suniye' },
  money: { speak: 'आज कुल बचत', show: 'Aaj kul bachat' },
  final: { speak: 'पूरे नोट्स सेव करें?', show: 'Save?' },
  sections: [
    { key: 'decisions', kind: 'approve', status: 'pending', speak: 'फ़ैसले: एक, ... सही है?', show: 'Faisle',
      items: [{ id: 'd1', number: 1, speak: 'a', show: 'a' }, { id: 'd2', number: 2, speak: 'b', show: 'b' }] },
    { key: 'issues', kind: 'approve', status: 'pending', speak: 'समस्याएँ: एक, ... सही है?', show: 'Samasya',
      items: [{ id: 'i1', number: 1, speak: 'c', show: 'c' }] },
  ],
}

const out = (answer: string | number | null): Understood => ({
  result: 'ok', answer, savings: null, repayment: null, fine: null, total: null, line: null, warnings: [], unusual: [], transcript: '',
})

function run(...events: Array<NotesEvent | ((s: NotesState) => NotesEvent)>): NotesState {
  return events.reduce<NotesState>((s, e) => reduceNotes(s, typeof e === 'function' ? e(s) : e), initialNotes())
}
const loaded: NotesEvent = { type: 'LOADED', script, phrases, autoplay: true }
const spoken = (s: NotesState): NotesEvent => ({ type: 'SPOKEN', seq: s.seq })
const answer = (a: string | number | null) => (s: NotesState): NotesEvent => ({ type: 'UNDERSTOOD', seq: s.seq, out: out(a) })
const doneSection = (s: NotesState): NotesEvent => ({ type: 'DONE_SECTION', seq: s.seq })
const heard = (text: string) => (s: NotesState): NotesEvent => ({ type: 'HEARD', seq: s.seq, alternatives: [{ text, confidence: 0.9 }] })

describe('notes read-back', () => {
  it('reads intro and money without listening, then asks about the first section', () => {
    let s = run(loaded)
    expect(s.effect).toMatchObject({ kind: 'speak', then: 'next' })
    s = run(loaded, spoken)
    expect(s.mode).toBe('money')
    s = run(loaded, spoken, spoken)
    expect(s.mode).toBe('section')
    expect(s.line?.speak).toContain('फ़ैसले')
    s = reduceNotes(s, spoken(s))
    expect(s.effect).toEqual({ kind: 'listen', expect: 'yes_no', timeoutMs: 5000 })
  })

  it('approve path: haan approves each section, then the final haan saves', () => {
    let s = run(loaded, spoken, spoken, spoken, answer('yes'))
    expect(s.effect).toEqual({ kind: 'approve_section', key: 'decisions' })
    s = run(loaded, spoken, spoken, spoken, answer('yes'), doneSection, spoken, answer('yes'), doneSection)
    expect(s.mode).toBe('final')
    s = reduceNotes(s, spoken(s))
    s = reduceNotes(s, answer('yes')(s))
    expect(s.effect).toEqual({ kind: 'approve_all' })
    s = reduceNotes(s, { type: 'APPROVED_ALL', seq: s.seq, line: { speak: 'नोट्स सेव हो गए।', show: 'Saved' } })
    expect(s.approved).toBe(true)
    expect(s.effect).toMatchObject({ kind: 'speak', chime: 'ok' })
  })

  it('correct path: nahi -> item number -> correct -> the member\'s words replace it -> section read again', () => {
    let s = run(loaded, spoken, spoken, spoken, answer('no'))
    expect(s.mode).toBe('which_item')
    s = run(loaded, spoken, spoken, spoken, answer('no'), spoken, answer(2))
    expect(s.item).toBe(2)
    expect(s.mode).toBe('remove_or_correct')
    s = reduceNotes(s, spoken(s))
    s = reduceNotes(s, answer('correct')(s))
    expect(s.mode).toBe('correct_text')
    expect(s.expect).toBe('free')
    s = reduceNotes(s, spoken(s))
    expect(s.effect).toEqual({ kind: 'listen', expect: 'free', timeoutMs: 10000 })
    s = reduceNotes(s, heard('हैंडपंप और नल खराब हैं')(s))
    expect(s.effect).toEqual({ kind: 'correct', itemIds: ['d2'], action: 'replace', text: 'हैंडपंप और नल खराब हैं' })
    s = reduceNotes(s, { type: 'CORRECTED', seq: s.seq })
    expect(s.effect).toEqual({ kind: 'reload' })
    s = reduceNotes(s, { type: 'RELOADED', seq: s.seq, script })
    expect(s.mode).toBe('section')
    expect(s.index).toBe(0)
  })

  it('remove path: a one-item section skips the number question', () => {
    let s = run(loaded, spoken, spoken, spoken, answer('yes'), doneSection, spoken, answer('no'))
    expect(s.mode).toBe('remove_or_correct')
    expect(s.item).toBe(1)
    s = reduceNotes(s, spoken(s))
    s = reduceNotes(s, answer('remove')(s))
    expect(s.effect).toEqual({ kind: 'correct', itemIds: ['i1'], action: 'remove', text: '' })
    // The section is gone after the reload: carry on to the final question.
    s = reduceNotes(reduceNotes(s, { type: 'CORRECTED', seq: s.seq }), { type: 'RELOADED', seq: s.seq + 1, script: { ...script, sections: [{ ...script.sections[0], status: 'approved' }] } })
    expect(s.mode).toBe('final')
  })

  it('taps work like voice, and three misses stop talking and wait for taps', () => {
    let s = run(loaded, spoken, spoken, spoken, { type: 'TAP_YES' })
    expect(s.effect).toEqual({ kind: 'approve_section', key: 'decisions' })
    s = run(loaded, spoken, spoken, spoken, answer(null), spoken, answer(null), spoken, answer(null))
    expect(s.status).toBe('waiting')
  })

  it('approved notes open in review mode without speaking', () => {
    const s = run({ type: 'LOADED', script: { ...script, status: 'approved' }, phrases, autoplay: true })
    expect(s.mode).toBe('review')
    expect(s.effect).toEqual({ kind: 'none' })
  })
})
