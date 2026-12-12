// Numbers into words she hears, and the read-back lines, with no network. A port of
// backend/app/voice/readback.py and core.phrases.say, using the same phrase templates
// (lang/hi/phrases.json, written by `python -m app.voice.phone_fixtures`). The same input gives
// exactly the server's line: src/voice/parity.test.ts checks it against the server's readback.json.
//
//   4550 -> "चार हज़ार पाँच सौ पचास" (spoken) and "₹4,550" (shown)
import { language } from './preferences'

/** A line to say (Devanagari) and to show (Roman). The same shape as the server's Line. */
export interface Line { speak: string; show: string }
/** [spoken, shown], e.g. ['सुनीता', 'Sunita']. */
export type Name = readonly [string, string]

export const MAX_SPEAKABLE = 99_99_999      // 99 lakh: far above any SHG amount

const canonical = (entry: string) => entry.split('|')[0]

/** What a language needs to say numbers and dates (its pack's lexicon.json). */
interface SpeechLexicon {
  units_devanagari: string[]
  units_roman: string[]
  multipliers: Record<string, string>
  hundred_alone?: string          // Marathi: 100 is "शंभर"
  hundreds_joined?: boolean       // Marathi: 200 is "दोनशे"
  months_devanagari?: string[]
}
type Phrases = Record<string, { speak: string; show: string }>

const LEXICONS = import.meta.glob<SpeechLexicon>('./lang/*/lexicon.json', { eager: true, import: 'default' })
const PHRASE_FILES = import.meta.glob<Phrases>('./lang/*/phrases.json', { eager: true, import: 'default' })
const lexiconOf = (lang: string) => LEXICONS[`./lang/${lang}/lexicon.json`] ?? LEXICONS['./lang/hi/lexicon.json']
const phrasesOf = (lang: string): Phrases | undefined => PHRASE_FILES[`./lang/${lang}/phrases.json`]

/** The languages whose phrases are on the phone. */
export function phoneLanguages(): string[] {
  return Object.keys(PHRASE_FILES).map((path) => path.split('/')[2])
}

/** The language the phone speaks: hers, once the phone has its phrases; else Hindi. */
export function speakingLanguage(): string {
  const chosen = language()
  return phrasesOf(chosen) ? chosen : 'hi'
}

function words(script: 'dev' | 'roman', lang: string) {
  const lex = lexiconOf(lang)
  const pick = script === 'dev' ? canonical : (v: string) => v.split('|')[1]
  return {
    units: (script === 'dev' ? lex.units_devanagari : lex.units_roman).map(canonical),
    mult: Object.fromEntries(Object.entries(lex.multipliers).map(([k, v]) => [k, pick(v)])),
    alone: lex.hundred_alone ? pick(lex.hundred_alone) : null,
    joined: Boolean(lex.hundreds_joined),
  }
}

function checkRupees(n: number): void {
  if (typeof n !== 'number' || !Number.isSafeInteger(n)) throw new TypeError(`amounts must be whole rupees, got ${n}`)
}

/** 4550 -> 'चार हज़ार पाँच सौ पचास'; with roman, 'chaar hazaar paanch sau pachaas'. In the language
 *  the phone speaks unless `lang` says another. */
export function toWords(n: number, { roman = false, lang = speakingLanguage() } = {}): string {
  checkRupees(n)
  if (n < 0 || n > MAX_SPEAKABLE) throw new RangeError(`amount out of range: ${n}`)
  const { units, mult, alone, joined } = words(roman ? 'roman' : 'dev', lang)
  if (n === 0) return units[0]
  if (n === 100) return alone ?? mult['100']            // "सौ", as people say it: "बचत सौ रुपये"
  const parts: string[] = []
  const lakh = Math.floor(n / 1_00_000)
  let rest = n % 1_00_000
  const thousand = Math.floor(rest / 1000); rest %= 1000
  const hundred = Math.floor(rest / 100); rest %= 100
  if (lakh) parts.push(units[lakh], mult['100000'])
  if (thousand) parts.push(units[thousand], mult['1000'])
  if (hundred && joined) parts.push(units[hundred] + mult['100'])   // "दोनशे", "पाचशे"
  else if (hundred) parts.push(units[hundred], mult['100'])
  if (rest) parts.push(units[rest])
  return parts.join(' ')
}

/** 150000 -> '₹1,50,000' (Indian grouping). */
export function formatRupees(n: number): string {
  checkRupees(n)
  const sign = n < 0 ? '-' : ''
  let digits = String(Math.abs(n))
  if (digits.length > 3) {
    let head = digits.slice(0, -3)
    const tail = digits.slice(-3)
    const groups: string[] = []
    while (head.length > 2) { groups.unshift(head.slice(-2)); head = head.slice(0, -2) }
    if (head) groups.unshift(head)
    digits = [...groups, tail].join(',')
  }
  return `${sign}₹${digits}`
}

const MONTHS_HI = ['जनवरी', 'फ़रवरी', 'मार्च',
  'अप्रैल', 'मई', 'जून', 'जुलाई',
  'अगस्त', 'सितंबर', 'अक्टूबर',
  'नवंबर', 'दिसंबर']
const MONTHS_EN = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

/** '2026-12-08' -> she hears 'आठ दिसंबर', sees '8 Dec'. */
export function dateLine(day: string): Line {
  const [, month, date] = day.split('-').map(Number)
  const lang = speakingLanguage()
  const months = (lexiconOf(lang).months_devanagari ?? MONTHS_HI).map(canonical)
  return { speak: `${toWords(date, { lang })} ${months[month - 1]}`, show: `${date} ${MONTHS_EN[month - 1]}` }
}

/** Fill a phrase in the language the phone speaks: numbers become words to speak and ₹ digits to
 *  show; a Line fills both. A phrase her language does not have yet is said whole in Hindi. */
export function say(key: string, values: { name?: Name } & Record<string, number | Line | Name | undefined> = {}): Line {
  let lang = speakingLanguage()
  let template = phrasesOf(lang)?.[key]
  if (!template) { lang = 'hi'; template = phrasesOf('hi')?.[key] }
  if (!template) throw new Error(`no phrase ${key} on the phone`)
  const speak: Record<string, string> = {}, show: Record<string, string> = {}
  for (const [k, v] of Object.entries(values)) {
    if (v === undefined) continue
    if (k === 'name') { [speak[k], show[k]] = v as Name; continue }
    if (typeof v === 'number') { speak[k] = toWords(v, { lang }); show[k] = formatRupees(v) }
    else { const line = v as Line; speak[k] = line.speak; show[k] = line.show }
  }
  const fill = (text: string, from: Record<string, string>) => text.replace(/\{(\w+)\}/g, (_, k: string) => {
    if (!(k in from)) throw new Error(`phrase ${key} needs ${k}`)
    return from[k]
  })
  return { speak: fill(template.speak, speak), show: fill(template.show, show) }
}

/** A plain count (not rupees): words to speak, digits to show. */
export const countLine = (n: number): Line => ({ speak: toWords(n), show: String(n) })

const join = (lines: Line[], sep: string, showSep = sep): Line =>
  ({ speak: lines.map((l) => l.speak).join(sep), show: lines.map((l) => l.show).join(showSep) })

/** 'बचत सौ रुपये, किस्त पाँच सौ रुपये, कुल छह सौ रुपये' and its Roman line. */
export function heardAmounts(savings: number | null = null, repayment: number | null = null,
  fine: number | null = null, total: number | null = null): Line {
  const parts = ([['savings', savings], ['repayment', repayment], ['fine', fine]] as const)
    .filter(([, amount]) => amount !== null).map(([field, amount]) => say(`rb_${field}`, { amount: amount! }))
  if (!parts.length) {
    if (total === null) throw new Error('nothing to read back')
    return say('rb_only_total', { amount: total })
  }
  if (parts.length > 1) parts.push(say('rb_total', { amount: (savings ?? 0) + (repayment ?? 0) + (fine ?? 0) }))
  return join(parts, ', ')
}

/** 'सुनीता जी, बचत सौ रुपये, किस्त पाँच सौ रुपये, कुल छह सौ रुपये। सही है?' */
export function readBack(name: Name, savings: number | null = null, repayment: number | null = null,
  fine: number | null = null, voluntary: number | null = null): Line {
  const who = say('rb_name', { name })
  let amounts = heardAmounts(savings, repayment, fine)
  if (voluntary) {
    const note = say('rb_voluntary_note', { amount: voluntary })
    amounts = { speak: `${amounts.speak}। ${note.speak}`, show: `${amounts.show}. ${note.show}` }
  }
  const question = say('rb_question')
  return { speak: `${who.speak}, ${amounts.speak}। ${question.speak}`, show: `${who.show}, ${amounts.show}. ${question.show}` }
}

/** A request read back before anything happens: 'सुनीता जी, लोन दस हज़ार रुपये। सही है?' */
export function readBackRequest(name: Name, kind: 'loan' | 'withdrawal', amount: number): Line {
  return say('rb_draft_request', { name, what: say(`rb_what_${kind}`), amount })
}

/** The group's money in or out (meetings.group_transactions). */
export type GroupMoneyKind = 'grant' | 'other_receipt' | 'expense' | 'bank_deposit' | 'bank_withdrawal' | 'vo_repayment'
const NEEDS_PURPOSE: readonly GroupMoneyKind[] = ['grant', 'other_receipt', 'expense']

/** 'समूह का खर्च एक सौ बीस रुपये: register aur pen। सही है?' Word for word the server's read_back_line. */
export function groupMoneyLine(kind: GroupMoneyKind, amount: number,
  { purpose = '', institution = '', interest = 0 }: { purpose?: string; institution?: string; interest?: number } = {}): Line {
  let what: Line
  if (kind === 'vo_repayment') what = say('group_tx_vo_repayment', { amount, interest, institution: { speak: institution, show: institution } })
  else if (NEEDS_PURPOSE.includes(kind)) what = say(`group_tx_${kind}`, { amount, purpose: { speak: purpose, show: purpose } })
  else what = say(`group_tx_${kind}`, { amount })
  const question = say('rb_question')
  return { speak: `${what.speak} ${question.speak}`, show: `${what.show} ${question.show}` }
}

/** What she owes at this meeting (meetings.agenda.Dues). */
export interface DuesAmounts { savings: number; instalment: number; fines: number; arrears: number }

/** "सुनीता जी, बचत सौ रुपये, किस्त पचास रुपये, कुल डेढ़ सौ रुपये।" Zero parts are not said. */
export function duesLine(name: Name, dues: DuesAmounts): Line {
  const parts = [say('dues_name', { name })]
  for (const [key, amount] of [['dues_savings', dues.savings], ['dues_instalment', dues.instalment],
    ['dues_fine', dues.fines], ['dues_arrears', dues.arrears]] as const) {
    if (amount) parts.push(say(key, { amount }))
  }
  const total = dues.savings + dues.instalment + dues.fines + dues.arrears
  parts.push(total ? say('dues_total', { amount: total }) : say('dues_nothing'))
  return { speak: parts.map((p) => p.speak).join(', ') + '।', show: parts.map((p) => p.show).join(', ') + '.' }
}
