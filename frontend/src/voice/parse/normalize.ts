// Step 1 of understanding: a raw transcript into clean, comparable tokens. A port of the server's
// backend/app/voice/parse/normalize.py, kept identical by src/voice/parity.test.ts.
//
// The same function runs on the transcript and on every lexicon entry, so the lexicon need not
// list हाँ and हां, ज़ and ज, or "paanch" and "panch" separately.
import lexiconHi from '../lang/hi/lexicon.json'

export const DEFAULT_LANGUAGE = 'hi'
/** Languages whose rules pass their corpus; a new one joins with its lexicon and fixtures. */
export const PARSER_LANGUAGES = ['hi'] as const

export type Lexicon = typeof lexiconHi
export const lexicon = (): Lexicon => lexiconHi

// Python's \d and \b are Unicode-aware; JavaScript's are not, so they are spelled out.
const DIGIT = '\\p{Nd}'
const WORD = '[\\p{L}\\p{N}_]'
const DEVANAGARI_DIGITS = '\u0966\u0967\u0968\u0969\u096a\u096b\u096c\u096d\u096e\u096f'
const ZERO_WIDTH = /[\u200b\u200c\u200d]/gu
const DIGIT_GROUP_COMMA = new RegExp(`(?<=${DIGIT}),(?=${DIGIT})`, 'gu')
const ZERO_DECIMALS = new RegExp(`(${DIGIT}+)\\.0+(?!${WORD})`, 'gu')
const DIGIT_THEN_OTHER = /(\p{Nd})(?=[^\p{Nd}\s])/gu
const OTHER_THEN_DIGIT = /(?<=[^\p{Nd}\s])(\p{Nd})/gu
// ASCII letters, digits and Devanagari letters and marks stay; the rest (punctuation, ₹, ।) is a space.
function kept(c: string): boolean {
  const n = c.codePointAt(0)!
  return (n >= 0x30 && n <= 0x39) || (n >= 0x61 && n <= 0x7a) || (n >= 0x900 && n <= 0x963) || (n >= 0x966 && n <= 0x97f)
}
const ROMAN = /^[a-z]+$/

/** paanch/panch, chaar/char, teen/tin, hazaar/hajar all become one string (lexicon too). */
export function squashRoman(token: string): string {
  let s = token.replaceAll('ee', 'i').replaceAll('oo', 'u').replaceAll('ou', 'au')
  s = s.replaceAll('w', 'v').replaceAll('z', 'j').replaceAll('q', 'k')
  s = s.replaceAll('chh', 'ch').replaceAll('chch', 'ch')
  s = s.replace(/(.)\1+/g, '$1')                    // collapse doubled letters: aa->a, tt->t
  if (s.length > 2 && s.endsWith('h') && 'aeiou'.includes(s[s.length - 2])) s = s.slice(0, -1)
  return s
}

function clean(text: string): string {
  let s = text.normalize('NFC')
  s = s.replace(/[\u0966-\u096f]/g, (d) => String(DEVANAGARI_DIGITS.indexOf(d)))
  s = s.replace(ZERO_WIDTH, '')
  s = s.replace(DIGIT_GROUP_COMMA, '')               // 1,500 and 1,50,000 -> plain digits
  s = s.replace(ZERO_DECIMALS, '$1')                 // 150.00 -> 150
  s = s.replace(DIGIT_THEN_OTHER, '$1 ')             // ₹150किस्त -> ₹150 किस्त
  s = s.replace(OTHER_THEN_DIGIT, ' $1')
  s = s.replaceAll('\u0901', '\u0902')                // chandrabindu to anusvara: हाँ -> हां
  s = s.replaceAll('\u093c', '').replaceAll('\u0903', '')   // nukta and visarga: ज़ -> ज, छः -> छ
  s = s.toLowerCase()
  return Array.from(s, (c) => (kept(c) ? c : ' ')).join('')
}

const words = (s: string) => s.split(' ').filter(Boolean)

function rawTokens(text: string): string[] {
  return words(clean(text)).map((t) => (ROMAN.test(t) ? squashRoman(t) : t))
}

let variantCache: Map<string, string> | null = null
function variants(): Map<string, string> {
  if (!variantCache) {
    variantCache = new Map()
    for (const [src, dst] of Object.entries(lexicon().variants)) {
      variantCache.set(rawTokens(src).join(' '), rawTokens(dst).join(' '))
    }
  }
  return variantCache
}

/** Clean a transcript and split it into normalised tokens. */
export function tokenize(text: string | null | undefined): string[] {
  const v = variants()
  return words(clean(text ?? '')).map((raw) => {
    const tok = ROMAN.test(raw) ? squashRoman(raw) : raw
    return v.get(tok) ?? tok
  })
}

export const normalizeText = (text: string): string => tokenize(text).join(' ')
/** One lexicon entry (may be several words, e.g. 'तीन सौ'). */
export const normalizeWord = normalizeText

/** A '|'-separated lexicon entry as a set of normalised tokens. */
export function wordSet(entry: string): Set<string> {
  return new Set(entry.split('|').filter((w) => w.trim()).map(normalizeWord))
}

const cachedSets = new Map<string, Set<string>>()
/** wordSet of a lexicon key, made once. */
export function lexiconWords(key: keyof Lexicon): Set<string> {
  let set = cachedSets.get(key)
  if (!set) {
    set = wordSet(lexicon()[key] as unknown as string)
    cachedSets.set(key, set)
  }
  return set
}
