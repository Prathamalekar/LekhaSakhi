// The cash count as data: the note counter's total, the difference, and what comes after the count.
import type { CashCount, NoteCounts, NoteKey } from '../store/types'

export const NOTES: Array<{ key: NoteKey; value: number }> = [
  { key: '500', value: 500 }, { key: '200', value: 200 }, { key: '100', value: 100 },
  { key: '50', value: 50 }, { key: '20', value: 20 }, { key: '10', value: 10 },
]

/** Notes times their value, plus coins (already in rupees). Whole rupees only. */
export function notesTotal(notes: NoteCounts): number {
  let total = notes.coins ?? 0
  for (const { key, value } of NOTES) total += (notes[key] ?? 0) * value
  return total
}

/** Add or take away one note (never below zero). */
export function bump(notes: NoteCounts, key: NoteKey, by: number): NoteCounts {
  return { ...notes, [key]: Math.max((notes[key] ?? 0) + by, 0) }
}

/** Only the notes she counted, for the server. */
export function counted(notes: NoteCounts): NoteCounts {
  return Object.fromEntries(Object.entries(notes).filter(([, n]) => (n ?? 0) > 0)) as NoteCounts
}

/** Before sending: the live difference while she counts (positive = short). */
export function differenceOf(expected: number, total: number): number {
  return expected - total
}

/**
 * After the server's answer:
 * seal    - closed: the seal comes next
 * decide  - counted, but proposals still wait for fingerprints
 * reason  - the cash differs: say why (or count again)
 */
export type AfterCount = 'seal' | 'decide' | 'reason'

export function afterCount(r: CashCount): AfterCount {
  if (r.closed) return 'seal'
  if ((r.matches || r.explained) && r.waiting_proposals > 0) return 'decide'
  return 'reason'
}
