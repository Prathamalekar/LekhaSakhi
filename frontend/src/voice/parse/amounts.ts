// Steps 4-5 of understanding: a type for each number, and the best of the recogniser's guesses.
// A port of backend/app/voice/parse/amounts.py. No money maths here: this only reads the sentence.
//
//   "सौ बचत, पाँच सौ किस्त"          -> clear: savings 100, repayment 500
//   "₹150 किश्त है और बजट ₹250"       -> clear: repayment 150, savings 250
//   "पाँच सौ"                         -> only_total: 500 (ask how it splits)
//   "सौ बचत, दो सौ बचत"               -> two_speakers
import { lexicon, lexiconWords, tokenize, wordSet } from './normalize'
import { findNumbers, type NumberSpan } from './numbers'

export const MAX_AMOUNT = 50_000       // whole rupees
const KEYWORD_WINDOW = 3               // a keyword must be within 3 meaningful words of its number
const LOW_CONFIDENCE = 0.7             // the recogniser's 0 means "unknown", not low

export type AmountsKind = 'clear' | 'only_total' | 'unclear' | 'two_speakers' | 'too_noisy'
export const FIELDS = ['savings', 'repayment', 'fine', 'voluntary', 'other'] as const
export type Field = typeof FIELDS[number]

export interface AmountsResult {
  kind: AmountsKind
  savings: number | null
  repayment: number | null
  fine: number | null
  voluntary: number | null
  other: number | null
  total: number | null
  warnings: string[]
  transcript: string
}

export interface Alternative { text: string; confidence?: number }

const empty = (kind: AmountsKind, transcript = ''): AmountsResult => ({
  kind, savings: null, repayment: null, fine: null, voluntary: null, other: null, total: null, warnings: [], transcript,
})

/** The amounts said, by field, leaving out the ones not said. */
export function amountsOf(r: AmountsResult): Partial<Record<Field, number>> {
  const out: Partial<Record<Field, number>> = {}
  for (const f of FIELDS) if (r[f] !== null) out[f] = r[f]!
  return out
}

export const isValid = (r: AmountsResult) => r.kind === 'clear' || r.kind === 'only_total'

let fieldWords: Array<[Field, Set<string>]> | null = null
export function fieldOf(token: string): Field | null {
  fieldWords ??= FIELDS.map((f) => [f, wordSet(lexicon().fields[f])])
  for (const [name, words] of fieldWords) if (words.has(token)) return name
  return null
}

/** Words between positions a and b, not counting fillers like रुपये / है / और. */
function distance(tokens: string[], a: number, b: number): number {
  const fillers = lexiconWords('fillers')
  const lo = Math.min(a, b), hi = Math.max(a, b)
  return 1 + tokens.slice(lo + 1, hi).filter((t) => !fillers.has(t)).length
}

type Keyword = [number, Field]

/** Field words and their places. A voluntary word next to a savings word is one keyword: voluntary. */
function keywords(tokens: string[]): Keyword[] {
  const found: Keyword[] = []
  tokens.forEach((t, i) => { const f = fieldOf(t); if (f) found.push([i, f]) })
  const voluntary = new Set(found.filter(([, f]) => f === 'voluntary').map(([i]) => i))
  return found.filter(([i, f]) => !(f === 'savings' && (voluntary.has(i - 1) || voluntary.has(i + 1))))
}

/** Each number gets the keyword next to it (see amounts.py for the rules of the gaps). */
function assignFields(tokens: string[], spans: NumberSpan[]): Array<Field | null> {
  const kws = keywords(tokens)
  const n = spans.length
  const gaps: Keyword[][] = Array.from({ length: n + 1 }, () => [])
  for (const kw of kws) gaps[spans.filter((s) => s.end < kw[0]).length].push(kw)

  const assigned: Array<Field | null> = new Array(n).fill(null)
  const used = new Set<number>()
  const near = (i: number, kw: Keyword) => {
    const s = spans[i]
    const edge = kw[0] > s.end ? s.end : s.start
    return distance(tokens, edge, kw[0]) <= KEYWORD_WINDOW
  }
  const take = (i: number, kw: Keyword) => {
    if (assigned[i] === null && !used.has(kw[0]) && near(i, kw)) {
      assigned[i] = kw[1]
      used.add(kw[0])
      return true
    }
    return false
  }
  for (let g = 1; g < n; g++) {
    if (gaps[g].length >= 2) {
      take(g - 1, gaps[g][0])
      take(g, gaps[g][gaps[g].length - 1])
    }
  }
  const keywordFirst = gaps[0].length > 0
  for (let i = 0; i < n; i++) {
    const left = gaps[i].length ? gaps[i][gaps[i].length - 1] : null
    const right = gaps[i + 1].length ? gaps[i + 1][0] : null
    for (const kw of keywordFirst ? [left, right] : [right, left]) {
      if (kw && take(i, kw)) break
    }
  }
  return assigned
}

/** How many different members are named in the sentence. */
function memberMentions(tokens: string[], members: string[][]): number {
  const present = new Set(tokens)
  return members.filter((aliases) => aliases.some((a) => tokenize(a).join(' ').split(' ').filter(Boolean)
    .every((t) => present.has(t)))).length
}

/** Read one transcript. `members` is a list of alias lists, to spot two people talking. */
export function parseAmounts(text: string | null | undefined, members: string[][] = []): AmountsResult {
  const tokens = tokenize(text)
  const result = empty('unclear', text ?? '')
  if (!tokens.length) { result.kind = 'too_noisy'; return result }
  if (members.length && memberMentions(tokens, members) > 1) {
    result.kind = 'two_speakers'
    result.warnings.push('two_names')
    return result
  }
  const { spans, warnings } = findNumbers(tokens)
  result.warnings.push(...warnings)
  if (!spans.length) { result.warnings.push('no_number'); return result }
  if (spans.some((s) => s.value > MAX_AMOUNT)) { result.warnings.push('out_of_range'); return result }

  const fields = assignFields(tokens, spans)
  const found = Object.fromEntries(FIELDS.map((f) => [f, [] as number[]])) as Record<Field, number[]>
  const untyped: number[] = []
  spans.forEach((span, i) => {
    const f = fields[i]
    if (f === null) untyped.push(span.value)
    else if (!found[f].includes(span.value)) found[f].push(span.value)
  })
  if (found.savings.length > 1) {
    result.kind = 'two_speakers'
    result.warnings.push('two_savings_amounts')
    return result
  }
  for (const f of FIELDS.slice(1)) {
    if (found[f].length > 1) { result.warnings.push(`conflicting_${f}`); return result }
  }
  for (const f of FIELDS) if (found[f].length) result[f] = found[f][0]
  const typed = amountsOf(result)

  if (warnings.length) return result                 // e.g. "साढ़े तीन" with no सौ: never guess money
  if (!Object.keys(typed).length) {
    if (untyped.length === 1) { result.kind = 'only_total'; result.total = untyped[0] }
    else result.warnings.push('several_numbers_no_keyword')
    return result
  }
  if (untyped.length) { result.warnings.push('number_without_keyword'); return result }
  result.kind = 'clear'
  result.total = Object.values(typed).reduce((a, b) => a + b, 0)
  return result
}

/** The first guess that reads as money; flags sound-alikes (सौ / साठ) and low confidence. */
export function parseBest(alternatives: Alternative[], members: string[][] = []): AmountsResult {
  if (!alternatives.length) return empty('too_noisy')
  const parsed = alternatives.map((alt) => [alt, parseAmounts(alt.text, members)] as const)
  const valid = parsed.filter(([, r]) => isValid(r))
  if (!valid.length) return parsed[0][1]
  const [alt, best] = valid[0]
  const key = (r: AmountsResult) => JSON.stringify([r.savings, r.repayment, r.fine, r.voluntary, r.other, r.total])
  if (valid.slice(1).some(([, r]) => key(r) !== key(best))) best.warnings.push('sound_alike')
  const confidence = alt.confidence ?? 0
  if (confidence > 0 && confidence < LOW_CONFIDENCE) {
    best.warnings.push('low_confidence')
    if (best.kind === 'clear') best.kind = 'unclear'  // the amounts stay as the guess: "मैंने शायद ___ सुना"
  }
  return best
}
