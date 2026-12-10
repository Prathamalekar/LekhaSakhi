// Reading the notes back for approval (docs/NOTES_ARCHITECTURE.md), as a pure reducer.
// Intro -> money (information only) -> each section: "सही है?" -> haan approves it; nahi asks which item,
// then remove or correct (the group's own words replace it, Gemini is not called again) -> final "save?".
// Like the turn machine, the state carries the next `effect`; useNotesFlow runs it and replies with `seq`.
import type { Alternative, Line, Phrases, Readback, Understood } from '../store/types'
import { phrase } from './machine'

export type NotesExpect = 'yes_no' | 'one_amount' | 'notes_action' | 'free'
export type NotesMode = 'loading' | 'intro' | 'money' | 'section' | 'which_item' | 'remove_or_correct'
  | 'correct_text' | 'final' | 'saving' | 'done' | 'review'
export type NotesStatus = 'speaking' | 'listening' | 'thinking' | 'waiting'

export const NOTES_LISTEN_MS: Record<NotesExpect, number> = { yes_no: 5000, one_amount: 5000, notes_action: 5000, free: 10000 }
const MAX_TRIES = 3

export type NotesEffect =
  | { kind: 'none' }
  | { kind: 'speak'; line: Line; then: 'listen' | 'next' | 'wait'; chime?: 'ok' }
  | { kind: 'listen'; expect: NotesExpect; timeoutMs: number }
  | { kind: 'understand'; expect: Exclude<NotesExpect, 'free'>; alternatives: Alternative[] }
  | { kind: 'approve_section'; key: string }
  | { kind: 'correct'; itemIds: string[]; action: 'remove' | 'replace'; text: string }
  | { kind: 'reload' }
  | { kind: 'approve_all' }

export interface NotesState {
  seq: number
  effect: NotesEffect
  mode: NotesMode
  status: NotesStatus
  expect: NotesExpect | null
  script: Readback | null
  index: number              // which section is being read
  item: number | null        // 1-based item number chosen for a fix
  line: Line | null
  heard: string
  tries: number
  error: string | null
  approved: boolean
  phrases: Phrases
}

export type NotesEvent =
  | { type: 'LOADED'; script: Readback; phrases: Phrases; autoplay: boolean }
  | { type: 'RELOADED'; seq: number; script: Readback }
  | { type: 'SPOKEN'; seq: number }
  | { type: 'HEARD'; seq: number; alternatives: Alternative[] }
  | { type: 'SILENCE'; seq: number }
  | { type: 'LISTEN_FAILED'; seq: number }
  | { type: 'UNDERSTOOD'; seq: number; out: Understood }
  | { type: 'DONE_SECTION'; seq: number }
  | { type: 'CORRECTED'; seq: number }
  | { type: 'APPROVED_ALL'; seq: number; line: Line }
  | { type: 'API_ERROR'; seq: number; message: string }
  | { type: 'START_READING' }
  | { type: 'TAP_YES' } | { type: 'TAP_NO' } | { type: 'TAP_SKIP' }
  | { type: 'TAP_ITEM'; number: number }
  | { type: 'TAP_ACTION'; action: 'remove' | 'correct' }
  | { type: 'TYPED'; text: string }
  | { type: 'LISTEN_AGAIN' }
  | { type: 'STOP' }

export function initialNotes(): NotesState {
  return { seq: 0, effect: { kind: 'none' }, mode: 'loading', status: 'waiting', expect: null, script: null,
    index: 0, item: null, line: null, heard: '', tries: 0, error: null, approved: false, phrases: {} }
}

function next(s: NotesState, effect: NotesEffect, patch: Partial<NotesState> = {}): NotesState {
  return { ...s, ...patch, effect, seq: s.seq + 1 }
}

function ask(s: NotesState, line: Line, expect: NotesExpect, patch: Partial<NotesState> = {}): NotesState {
  return next(s, { kind: 'speak', line, then: 'listen' }, { status: 'speaking', expect, line, error: null, ...patch })
}

const section = (s: NotesState) => s.script?.sections[s.index] ?? null

/** Read section i (skipping approved ones), or go to the final question. */
function readFrom(s: NotesState, index: number): NotesState {
  const sections = s.script?.sections ?? []
  let i = index
  while (i < sections.length && sections[i].status === 'approved') i++
  if (i >= sections.length) {
    const final = s.script?.final ?? phrase(s.phrases, 'notes_final')
    return ask(s, final, 'yes_no', { mode: 'final', index: i, item: null, tries: 0 })
  }
  return ask(s, sections[i], 'yes_no', { mode: 'section', index: i, item: null, tries: 0 })
}

/** A miss: ask the same question again; after three, stop talking and wait for taps. */
function retry(s: NotesState): NotesState {
  const tries = s.tries + 1
  if (tries >= MAX_TRIES || !s.line || !s.expect) return next(s, { kind: 'none' }, { status: 'waiting', tries })
  return ask(s, s.line, s.expect, { tries })
}

function onAnswer(s: NotesState, answer: string | number | null): NotesState {
  const sec = section(s)
  switch (s.mode) {
    case 'section':
      if (!sec) return s
      if (answer === 'yes') return next(s, { kind: 'approve_section', key: sec.key }, { status: 'thinking' })
      if (answer === 'no') {
        if (sec.kind === 'uncertain') {   // "keep these in the notes?" no -> remove them
          return next(s, { kind: 'correct', itemIds: sec.items.map((i) => i.id), action: 'remove', text: '' }, { status: 'thinking' })
        }
        if (sec.items.length === 1) {
          return ask(s, phrase(s.phrases, 'notes_remove_or_correct'), 'notes_action', { mode: 'remove_or_correct', item: 1, tries: 0 })
        }
        return ask(s, phrase(s.phrases, 'notes_which_item'), 'one_amount', { mode: 'which_item', tries: 0 })
      }
      return retry(s)
    case 'which_item':
      if (typeof answer === 'number' && sec && answer >= 1 && answer <= sec.items.length) {
        return ask(s, phrase(s.phrases, 'notes_remove_or_correct'), 'notes_action', { mode: 'remove_or_correct', item: answer, tries: 0 })
      }
      return retry(s)
    case 'remove_or_correct':
      if (answer === 'remove' && sec && s.item) {
        return next(s, { kind: 'correct', itemIds: [sec.items[s.item - 1].id], action: 'remove', text: '' }, { status: 'thinking' })
      }
      if (answer === 'correct') return ask(s, phrase(s.phrases, 'notes_say_correct'), 'free', { mode: 'correct_text', tries: 0 })
      return retry(s)
    case 'final':
      if (answer === 'yes') return next(s, { kind: 'approve_all' }, { status: 'thinking', mode: 'saving' })
      if (answer === 'no') {
        const kept = phrase(s.phrases, 'notes_kept_draft')
        return next(s, { kind: 'speak', line: kept, then: 'wait' }, { status: 'speaking', line: kept, mode: 'done', expect: null })
      }
      return retry(s)
    default:
      return s
  }
}

function replaceWith(s: NotesState, text: string): NotesState {
  const sec = section(s)
  if (!sec || !s.item || !text.trim()) return s
  return next(s, { kind: 'correct', itemIds: [sec.items[s.item - 1].id], action: 'replace', text: text.trim() },
    { status: 'thinking', heard: text.trim() })
}

export function reduceNotes(s: NotesState, e: NotesEvent): NotesState {
  if ('seq' in e && e.seq !== s.seq) return s
  switch (e.type) {
    case 'LOADED': {
      const base: NotesState = { ...initialNotes(), seq: s.seq, script: e.script, phrases: e.phrases,
        approved: e.script.status === 'approved' }
      if (!e.autoplay || e.script.status !== 'draft') return next(base, { kind: 'none' }, { mode: 'review' })
      return next(base, { kind: 'speak', line: e.script.intro, then: 'next' }, { mode: 'intro', status: 'speaking', line: e.script.intro })
    }
    case 'START_READING':
      if (!s.script || s.script.status !== 'draft') return s
      return next(s, { kind: 'speak', line: s.script.intro, then: 'next' },
        { mode: 'intro', status: 'speaking', line: s.script.intro, index: 0 })
    case 'SPOKEN': {
      if (s.effect.kind !== 'speak') return s
      if (s.effect.then === 'listen' && s.expect) {
        return next(s, { kind: 'listen', expect: s.expect, timeoutMs: NOTES_LISTEN_MS[s.expect] }, { status: 'listening' })
      }
      if (s.effect.then === 'next') {
        if (s.mode === 'intro' && s.script) {
          return next(s, { kind: 'speak', line: s.script.money, then: 'next' }, { mode: 'money', status: 'speaking', line: s.script.money })
        }
        if (s.mode === 'money') return readFrom(s, 0)
      }
      return next(s, { kind: 'none' }, { status: 'waiting' })
    }
    case 'HEARD': {
      const alternatives = e.alternatives.filter((a) => a.text.trim())
      if (!alternatives.length) return retry(s)
      if (s.mode === 'correct_text') return replaceWith(s, alternatives[0].text)
      if (!s.expect || s.expect === 'free') return s
      return next(s, { kind: 'understand', expect: s.expect, alternatives },
        { status: 'thinking', heard: alternatives[0].text })
    }
    case 'UNDERSTOOD':
      return onAnswer(s, e.out.answer ?? null)
    case 'SILENCE':
      return retry(s)
    case 'LISTEN_FAILED':
      return next(s, { kind: 'none' }, { status: 'waiting' })
    case 'DONE_SECTION':
      return readFrom({ ...s, script: s.script && { ...s.script, sections: s.script.sections.map((x, i) =>
        i === s.index ? { ...x, status: 'approved' } : x) } }, s.index + 1)
    case 'CORRECTED':
      return next(s, { kind: 'reload' }, { status: 'thinking' })
    case 'RELOADED': {
      // Read the corrected section again; if it is now empty, carry on with the one that took its place.
      const key = section(s)?.key
      const at = e.script.sections.findIndex((x) => x.key === key)
      return readFrom({ ...s, script: e.script }, at >= 0 ? at : s.index)
    }
    case 'APPROVED_ALL':
      return next(s, { kind: 'speak', line: e.line, then: 'wait', chime: 'ok' },
        { mode: 'done', status: 'speaking', line: e.line, approved: true, expect: null })
    case 'API_ERROR':
      return next(s, { kind: 'none' }, { status: 'waiting', error: e.message })
    case 'TAP_YES':
    case 'TAP_NO':
      if (s.expect !== 'yes_no' || s.status === 'thinking') return s
      return onAnswer(s, e.type === 'TAP_YES' ? 'yes' : 'no')
    case 'TAP_SKIP':
      if (s.mode !== 'section') return s
      return readFrom(s, s.index + 1)
    case 'TAP_ITEM':
      if (s.mode !== 'which_item' && s.mode !== 'section') return s
      return onAnswer({ ...s, mode: 'which_item' }, e.number)
    case 'TAP_ACTION':
      if (s.mode !== 'remove_or_correct') return s
      return onAnswer(s, e.action)
    case 'TYPED':
      if (s.mode !== 'correct_text') return s
      return replaceWith(s, e.text)
    case 'LISTEN_AGAIN':
      if (!s.expect || s.status === 'speaking' || s.status === 'thinking') return s
      return next(s, { kind: 'listen', expect: s.expect, timeoutMs: NOTES_LISTEN_MS[s.expect] }, { status: 'listening', error: null })
    case 'STOP':
      return next(s, { kind: 'none' }, { mode: 'review', status: 'waiting', expect: null })
    default:
      return s
  }
}
