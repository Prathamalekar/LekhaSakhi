// Member names in speech, across scripts. A port of backend/app/voice/parse/names.py: every
// spelling ("सुनीता", "sunita", "एसयूएन…" spelled as letters) goes to one Roman key, matched
// exactly, by alias, or fuzzily with the same similarity as Python's difflib.
import { lexiconWords, squashRoman, tokenize } from './normalize'

// ---- Devanagari -> Roman (for matching only) ---------------------------------------------------

const CONS: Record<string, string> = {
  क: 'k', ख: 'kh', ग: 'g', घ: 'gh', ङ: 'n', च: 'ch', छ: 'chh', ज: 'j', झ: 'jh', ञ: 'n',
  ट: 't', ठ: 'th', ड: 'd', ढ: 'dh', ण: 'n', त: 't', थ: 'th', द: 'd', ध: 'dh', न: 'n',
  प: 'p', फ: 'ph', ब: 'b', भ: 'bh', म: 'm', य: 'y', र: 'r', ल: 'l', व: 'v', श: 'sh',
  ष: 'sh', स: 's', ह: 'h',
}
const VOWELS: Record<string, string> = { अ: 'a', आ: 'aa', इ: 'i', ई: 'ee', उ: 'u', ऊ: 'oo', ऋ: 'ri', ए: 'e', ऐ: 'ai', ओ: 'o', औ: 'au' }
const MATRAS: Record<string, string> = { 'ा': 'aa', 'ि': 'i', 'ी': 'ee', 'ु': 'u', 'ू': 'oo', 'ृ': 'ri', 'े': 'e', 'ै': 'ai', 'ो': 'o', 'ौ': 'au' }
const VIRAMA = '्'

export function devanagariToRoman(word: string): string {
  const chars = Array.from(word)
  const out: string[] = []
  chars.forEach((ch, i) => {
    const next = chars[i + 1] ?? ''
    if (ch in CONS) {
      out.push(CONS[ch])
      if (next && !(next in MATRAS) && next !== VIRAMA) out.push('a')   // the inherent "a", not at the end
    } else if (ch in MATRAS) out.push(MATRAS[ch])
    else if (ch in VOWELS) out.push(VOWELS[ch])
    else if (ch === 'ं' || ch === 'ँ') out.push('n')
    else if (/^[A-Za-z0-9]$/.test(ch)) out.push(ch.toLowerCase())
  })
  return out.join('')
}

// ---- Roman -> Devanagari (to speak a name typed only in English) -------------------------------

const R_CONS: Array<[string, string]> = [
  ['chh', 'छ'], ['kh', 'ख'], ['gh', 'घ'], ['ch', 'च'], ['jh', 'झ'], ['th', 'थ'], ['dh', 'ध'], ['ph', 'फ'],
  ['bh', 'भ'], ['sh', 'श'], ['k', 'क'], ['g', 'ग'], ['j', 'ज'], ['t', 'त'], ['d', 'द'], ['n', 'न'],
  ['p', 'प'], ['f', 'फ'], ['b', 'ब'], ['m', 'म'], ['y', 'य'], ['r', 'र'], ['l', 'ल'], ['v', 'व'],
  ['w', 'व'], ['s', 'स'], ['h', 'ह'], ['z', 'ज़'], ['q', 'क'], ['c', 'क'], ['x', 'क्स'],
]
const R_VOWELS: Array<[string, string, string]> = [
  ['aa', 'आ', 'ा'], ['ee', 'ई', 'ी'], ['ii', 'ई', 'ी'], ['oo', 'ऊ', 'ू'], ['uu', 'ऊ', 'ू'],
  ['ai', 'ऐ', 'ै'], ['au', 'औ', 'ौ'], ['a', 'अ', ''], ['i', 'इ', 'ि'], ['u', 'उ', 'ु'],
  ['e', 'ए', 'े'], ['o', 'ओ', 'ो'],
]
const at = <T extends string[]>(text: string, i: number, table: T[]): T | undefined => table.find((e) => text.startsWith(e[0], i))

/** 'sangeeta' -> 'संगीता', 'anita' -> 'अनिता'. Good enough to be spoken and matched. */
export function romanToDevanagari(name: string): string {
  const words: string[] = []
  for (const word of name.toLowerCase().split(/\s+/).filter(Boolean)) {
    const out: string[] = []
    let i = 0, prevCons = false
    while (i < word.length) {
      const v = at(word, i, R_VOWELS)
      if (v) {
        const atEnd = i + v[0].length === word.length
        if (prevCons) out.push(v[0] === 'a' && atEnd && word.length > 2 ? 'ा' : v[2])
        else out.push(v[1])
        i += v[0].length
        prevCons = false
        continue
      }
      const c = at(word, i, R_CONS)
      if (!c) { i += 1; continue }
      const following = at(word, i + c[0].length, R_CONS)
      if ((c[0] === 'n' || c[0] === 'm') && !prevCons && following && 'kgcjtdpb'.includes(following[0][0]) && i > 0) {
        out.push('ं')                                                   // sangeeta: n before g
      } else {
        if (prevCons) out.push(VIRAMA)                                  // a consonant cluster
        out.push(c[1])
        prevCons = true
        i += c[0].length
        continue
      }
      i += c[0].length
    }
    words.push(out.join(''))
  }
  return words.filter(Boolean).join(' ')
}

// ---- Spelled-out letters: "एएलएचआईए" -> "alhia" -------------------------------------------------

const LETTERS: Array<[string, string]> = [   // longest first, as names.py sorts them
  ['डब्ल्यू', 'w'], ['क्यू', 'q'], ['एक्स', 'x'],
  ['ज़ेड', 'z'], ['जेड', 'z'], ['वाई', 'y'], ['आई', 'i'],
  ['एफ', 'f'], ['एच', 'h'], ['एल', 'l'], ['एम', 'm'], ['एन', 'n'],
  ['आर', 'r'], ['एस', 's'], ['बी', 'b'], ['सी', 'c'], ['डी', 'd'],
  ['जी', 'g'], ['जे', 'j'], ['के', 'k'], ['पी', 'p'], ['टी', 't'],
  ['यू', 'u'], ['वी', 'v'], ['ए', 'a'], ['ई', 'e'], ['ओ', 'o'],
]

/** If the whole token is English letter names in Devanagari, the letters; else null. */
export function spelledLetters(token: string): string | null {
  let i = 0
  const out: string[] = []
  while (i < token.length) {
    const hit = LETTERS.find(([dev]) => token.startsWith(dev, i))
    if (!hit) return null
    out.push(hit[1])
    i += hit[0].length
  }
  return out.length >= 3 ? out.join('') : null
}

/** One comparable Roman key for any spelling of a name. */
export function nameKey(text: string): string {
  const parts: string[] = []
  for (let tok of text.split(/\s+/).filter(Boolean)) {
    if (/[ऀ-ॿ]/.test(tok)) tok = spelledLetters(tok) ?? devanagariToRoman(tok)
    parts.push(squashRoman(Array.from(tok.toLowerCase()).filter((c) => /[\p{L}\p{N}]/u.test(c)).join('')))
  }
  return parts.filter(Boolean).join(' ')
}

// ---- Python's difflib.SequenceMatcher(None, a, b).ratio() ---------------------------------------

/** The same similarity as difflib, step for step, so a name scores the same on both sides. */
export function similarity(textA: string, textB: string): number {
  const a = Array.from(textA), b = Array.from(textB)              // code points, as Python counts
  const b2j = new Map<string, number[]>()
  b.forEach((ch, j) => { const list = b2j.get(ch); if (list) list.push(j); else b2j.set(ch, [j]) })
  if (b.length >= 200) {                                      // autojunk: drop the very common
    const ntest = Math.floor(b.length / 100) + 1
    for (const [ch, idxs] of [...b2j]) if (idxs.length > ntest) b2j.delete(ch)
  }
  const longest = (alo: number, ahi: number, blo: number, bhi: number): [number, number, number] => {
    let besti = alo, bestj = blo, bestsize = 0
    let j2len = new Map<number, number>()
    for (let i = alo; i < ahi; i++) {
      const next = new Map<number, number>()
      for (const j of b2j.get(a[i]) ?? []) {
        if (j < blo) continue
        if (j >= bhi) break
        const k = (j2len.get(j - 1) ?? 0) + 1
        next.set(j, k)
        if (k > bestsize) { besti = i - k + 1; bestj = j - k + 1; bestsize = k }
      }
      j2len = next
    }
    while (besti > alo && bestj > blo && a[besti - 1] === b[bestj - 1]) { besti--; bestj--; bestsize++ }
    while (besti + bestsize < ahi && bestj + bestsize < bhi && a[besti + bestsize] === b[bestj + bestsize]) bestsize++
    return [besti, bestj, bestsize]
  }
  let matches = 0
  const queue: Array<[number, number, number, number]> = [[0, a.length, 0, b.length]]
  while (queue.length) {
    const [alo, ahi, blo, bhi] = queue.pop()!
    const [i, j, k] = longest(alo, ahi, blo, bhi)
    if (k) {
      matches += k
      if (alo < i && blo < j) queue.push([alo, i, blo, j])
      if (i + k < ahi && j + k < bhi) queue.push([i + k, ahi, j + k, bhi])
    }
  }
  const length = a.length + b.length
  return length ? (2 * matches) / length : 1
}

/** Python's round(x, 3): to nearest, an exact half to even. */
export function round3(x: number): number {
  const y = x * 1000
  const floor = Math.floor(y)
  if (y - floor === 0.5) return (floor % 2 === 0 ? floor : floor + 1) / 1000
  return Number(x.toFixed(3))
}

// ---- Matching -----------------------------------------------------------------------------------

export interface Person {
  id: string
  name_roman: string
  name_devanagari: string
  aliases: string[]
}

export interface MemberMatch {
  member: Person | null
  confidence: number
  heard: string
  /** The two members it could not choose between ("सुनीता या सुनैना?"). */
  candidates: Person[]
}

interface Mention { member: Person; heard: string; exact: boolean }

const FUZZY = 0.8
const EXACT = 1          // the confidence of an exact name or alias (a confidence is never above it)
const HONORIFICS = new Set(['जी', 'ji', 'didi', 'दीदी'])

export class NameIndex {
  people: Person[]
  private exact = new Map<string, Person>()
  private keys: Array<[string, Person]> = []
  private skip: Set<string>

  constructor(people: Iterable<Person>) {
    this.people = [...people]
    for (const p of this.people) {
      for (const form of [p.name_roman, p.name_devanagari, ...p.aliases]) {
        for (const tok of [tokenize(form).join(' '), form.toLowerCase().trim()]) {
          if (tok && !this.exact.has(tok)) this.exact.set(tok, p)
        }
        const key = nameKey(form)
        if (key) this.keys.push([key, p])
      }
    }
    this.skip = new Set([...lexiconWords('fillers'), ...lexiconWords('yes'), ...lexiconWords('no'), ...lexiconWords('honorific')])
  }

  /** [person, exact]: exact names and aliases first, then spelled letters and fuzzy keys. */
  resolve(text: string | null): [Person | null, boolean] {
    if (!text || !text.trim()) return [null, true]
    const scored = this.score(text)
    return [scored.member, scored.member !== null && scored.confidence >= EXACT]
  }

  /** The best member for a name: 1.0 for an exact name or alias, else the fuzzy similarity. */
  score(text: string | null): MemberMatch {
    const heard = (text ?? '').trim()
    const none = (confidence: number, candidates: Person[] = []): MemberMatch => ({ member: null, confidence, heard, candidates })
    if (!heard) return none(0)
    const cleaned = tokenize(heard).filter((t) => !HONORIFICS.has(t)).join(' ')
    for (const form of [cleaned, heard.toLowerCase()]) {
      const p = this.exact.get(form)
      if (p) return { member: p, confidence: 1, heard, candidates: [] }
    }
    const key = nameKey(cleaned || heard)
    if (!key || Array.from(key.replaceAll(' ', '')).length < 3) return none(0)
    const best = new Map<string, [number, Person]>()
    for (const [k, p] of this.keys) {
      const ratio = similarity(key, k)
      if (ratio > (best.get(p.id)?.[0] ?? -1)) best.set(p.id, [ratio, p])
    }
    const scored = [...best.values()].sort((x, y) => y[0] - x[0])
    if (!scored.length) return none(0)
    const top = scored[0]
    const confidence = round3(top[0])
    if (top[0] < FUZZY) return none(confidence)
    if (scored.length > 1 && scored[1][0] > top[0] - 0.05) return none(confidence, [top[1], scored[1][1]])
    return { member: top[1], confidence, heard, candidates: [] }
  }

  /** Every member named in a sentence, in order, each once. */
  mentions(text: string): Mention[] {
    const tokens = tokenize(text)
    const found: Mention[] = []
    const seen = new Set<string>()
    let i = 0
    while (i < tokens.length) {
      let hit: [Person, string, boolean, number] | null = null
      for (const width of [2, 1]) {
        const chunk = tokens.slice(i, i + width).join(' ')
        if (width === 1 && (this.skip.has(chunk) || /^[0-9]+$/.test(chunk) || chunk.length < 3)) break
        const [person, exact] = this.resolve(chunk)
        if (person) { hit = [person, chunk, exact, width]; break }
      }
      if (hit) {
        if (!seen.has(hit[0].id)) { found.push({ member: hit[0], heard: hit[1], exact: hit[2] }); seen.add(hit[0].id) }
        i += hit[3]
      } else i += 1
    }
    return found
  }
}

/** Who was named: the whole text as a name first, then the one member named inside a sentence. */
export function matchMember(text: string | null, directory: NameIndex | Iterable<Person>): MemberMatch {
  const index = directory instanceof NameIndex ? directory : new NameIndex(directory)
  const whole = index.score(text)
  if (whole.member || whole.candidates.length) return whole
  const found = index.mentions(text ?? '')
  if (found.length === 1) {
    const named = index.score(found[0].heard)
    return { member: found[0].member, confidence: named.confidence, heard: found[0].heard, candidates: [] }
  }
  if (found.length > 1) return { member: null, confidence: 0, heard: (text ?? '').trim(), candidates: found.slice(0, 2).map((m) => m.member) }
  return whole
}

/** A member as the parser sees her, with a Devanagari spelling for a name typed only in English. */
export function personOf(m: { id: string; name_roman: string; name_devanagari?: string | null }, variants: string[] = []): Person {
  let dev = m.name_devanagari ?? ''
  if (!dev || dev === m.name_roman) dev = romanToDevanagari(m.name_roman) || m.name_roman
  return { id: m.id, name_roman: m.name_roman, name_devanagari: dev, aliases: [...variants] }
}
