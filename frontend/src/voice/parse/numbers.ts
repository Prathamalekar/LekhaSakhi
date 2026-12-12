// Step 3 of understanding: spoken numbers in a token list, read as whole numbers. A port of
// backend/app/voice/parse/numbers.py: digits, Hindi in Devanagari and Roman, English, mixed, and
// fractions (डेढ़ सौ 150, ढाई सौ 250, साढ़े तीन सौ 350, सवा सौ 125, पौने दो सौ 175) kept in
// quarters, so every step is whole-number maths.
import { lexicon, normalizeWord, tokenize, wordSet } from './normalize'

type Kind = 'unit' | 'mult' | 'frac_fixed' | 'frac_mod' | 'connector'
interface Word { kind: Kind; value: number | string; englishTens?: boolean }

/** Quarters added by each modifier: साढ़े n = n + 2/4, सवा n = n + 1/4, पौने n = n - 1/4. */
const MODIFIER_QUARTERS: Record<string, number> = { sadhe: 2, sava: 1, paune: -1 }

export interface NumberSpan {
  value: number
  start: number   // the first token of this number
  end: number     // the last token (inclusive)
}

let vocab: Map<string, Word> | null = null
function vocabulary(): Map<string, Word> {
  if (vocab) return vocab
  const lex = lexicon()
  const v = new Map<string, Word>()
  const add = (token: string, word: Word) => {
    const existing = v.get(token)
    if (existing && (existing.kind !== word.kind || existing.value !== word.value || !!existing.englishTens !== !!word.englishTens)) {
      throw new Error(`lexicon collision: ${token} is both ${existing.kind} and ${word.kind}`)
    }
    v.set(token, word)
  }
  for (const script of ['units_devanagari', 'units_roman'] as const) {
    lex[script].forEach((entry, value) => { for (const tok of wordSet(entry)) add(tok, { kind: 'unit', value }) })
  }
  for (const [word, value] of Object.entries(lex.units_english)) add(normalizeWord(word), { kind: 'unit', value })
  for (const [word, value] of Object.entries(lex.tens_english)) add(normalizeWord(word), { kind: 'unit', value, englishTens: true })
  for (const [value, entry] of Object.entries(lex.multipliers)) for (const tok of wordSet(entry)) add(tok, { kind: 'mult', value: Number(value) })
  for (const [q, entry] of Object.entries(lex.fractions_fixed)) for (const tok of wordSet(entry)) add(tok, { kind: 'frac_fixed', value: Number(q) })
  for (const [name, entry] of Object.entries(lex.fractions_modifier)) for (const tok of wordSet(entry)) add(tok, { kind: 'frac_mod', value: name })
  for (const word of lex.english_connectors) add(normalizeWord(word), { kind: 'connector', value: 0 })
  vocab = v
  return v
}

export function classifyToken(token: string): Word | undefined {
  if (/^[0-9]+$/.test(token)) return { kind: 'unit', value: Number(token) }
  return vocabulary().get(token)
}

/** Every number in the tokens, and warnings (e.g. a fraction with no सौ after it). */
export function findNumbers(tokens: string[]): { spans: NumberSpan[]; warnings: string[] } {
  const spans: NumberSpan[] = []
  const warnings: string[] = []
  // One number being built, Indian style: total holds the lakh and thousand parts, current the rest.
  let total = 0, current = 0
  let start: number | null = null, end: number | null = null
  let last: Word | null = null
  let quarters: number | null = null     // a fraction waiting for सौ/हज़ार/लाख
  let modifier: string | null = null     // साढ़े/सवा/पौने waiting for a number
  const reset = () => { total = 0; current = 0; start = null; end = null; last = null; quarters = null; modifier = null }
  const active = () => start !== null
  const touch = (i: number, word: Word) => { if (start === null) start = i; end = i; last = word }
  const flush = () => {
    if (!active()) return
    if (quarters !== null || modifier !== null) warnings.push('fraction_without_multiplier')  // "साढ़े तीन" = 3.5 rupees
    else spans.push({ value: total + current, start: start!, end: end! })
    reset()
  }

  tokens.forEach((tok, i) => {
    const word = classifyToken(tok)
    if (!word) { flush(); return }
    const lastWord = last as Word | null
    if (word.kind === 'connector') {
      // "one hundred and fifty": skip "and" only right after a multiplier.
      if (!(active() && lastWord && lastWord.kind === 'mult')) flush()
      return
    }
    if (word.kind === 'unit') {
      const n = word.value as number
      if (modifier !== null) {                                     // साढ़े तीन ...
        quarters = 4 * n + MODIFIER_QUARTERS[modifier]
        modifier = null
        touch(i, word)
        return
      }
      if (quarters !== null) flush()                               // "डेढ़ पाँच": not a number we know
      else if (lastWord && lastWord.kind === 'unit') {
        if (!(lastWord.englishTens && n < 10 && !word.englishTens)) flush()   // "पाँच सात": two numbers
      }
      current += n
      touch(i, word)
      return
    }
    if (word.kind === 'mult') {
      const m = word.value as number
      if (modifier !== null) {                                     // "सवा सौ" = 1¼ × 100
        quarters = 4 + MODIFIER_QUARTERS[modifier]
        modifier = null
      }
      if (quarters !== null) {
        const quartersValue = quarters * m
        quarters = null
        if (quartersValue % 4) {
          warnings.push('fraction_not_whole_rupees')
          touch(i, word)
          reset()
          return
        }
        const part = quartersValue / 4
        if (m === 100) current += part
        else { total += part; current = 0 }                        // डेढ़ हज़ार = 1500
      } else if (m === 100) {
        if (current >= 100) flush()                                // "पाँच सौ सौ": a new number
        current = (current || 1) * 100
      } else {
        total += (current || 1) * m
        current = 0
      }
      touch(i, word)
      return
    }
    // A fraction word: डेढ़ / ढाई, or साढ़े / सवा / पौने.
    if (active() && lastWord && lastWord.kind === 'unit') flush()
    if (word.kind === 'frac_fixed') quarters = word.value as number
    else modifier = word.value as string
    touch(i, word)
  })
  flush()
  return { spans, warnings }
}

/** The single number in a phrase, or null if there is none or more than one. */
export function parseNumber(text: string): number | null {
  const { spans, warnings } = findNumbers(tokenize(text))
  return spans.length === 1 && !warnings.length ? spans[0].value : null
}
