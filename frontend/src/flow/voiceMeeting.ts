// What an office bearer says at each step of the meeting, understood with no network and no AI:
// who came ("sab aayi hain, sirf Geeta nahi aayi"), a loan request ("Sunita ko das hazaar, chhe
// mahine, bhains ke liye") and the group's money ("do hazaar bank mein jama kiye"). Each answer is
// only a draft: the screen reads it back and nothing is kept before "haan".
import { MAX_CASH } from '../voice/parse/intents'
import { NameIndex, type Person } from '../voice/parse/names'
import { lexiconWords, tokenize } from '../voice/parse/normalize'
import { findNumbers } from '../voice/parse/numbers'

const ALL = new Set(['all', 'everyone', 'everybody', 'sab', 'sabhi', 'saari', 'sari', 'saare', 'sare', 'puri', 'poori', 'सब', 'सभी', 'सारी', 'सारे', 'पूरी'])
const ABSENT = new Set(['nahi', 'nahin', 'nai', 'absent', 'not', 'didnt', 'didn', 'missing', 'except', 'chhodkar', 'chodkar', 'siway', 'sivay', 'छोड़कर', 'सिवाय', 'सिवा', 'chhutti', 'chutti', 'beemar', 'bimar', 'gayab', 'bahar',
  'नहीं', 'नही', 'छुट्टी', 'बीमार', 'गायब', 'बाहर'])
const CLAUSE = /[,।.;]|\b(?:lekin|par|magar|bas|sirf|aur|लेकिन|पर|मगर|बस|सिर्फ|और)\b/u

/** The sentence in clauses; a clause that is only names joins the next ("Geeta aur Rekha beemar hain"). */
function clauses(text: string, index: NameIndex): string[] {
  const parts = text.split(CLAUSE).map((c) => c.trim()).filter(Boolean)
  const out: string[] = []
  let carry = ''
  for (const part of parts) {
    const joined = carry ? `${carry} ${part}` : part
    const named = index.mentions(part).reduce((n, m) => n + tokenize(m.heard).length, 0)
    if (named > 0 && named >= tokenize(part).length) { carry = joined; continue }
    out.push(joined)
    carry = ''
  }
  if (carry) out.push(carry)
  return out
}

const hasAny = (text: string, words: Set<string>) => tokenize(text).some((t) => words.has(t))
const noWords = () => new Set([...ABSENT, ...lexiconWords('no')])

export interface AttendanceHeard { present: string[]; absent: string[]; everyone: boolean }

/** Who came. "Sab aayi hain" marks everyone, less anyone named with "nahi"; so does naming only
 *  who did not come. Else the names said without "nahi" are the ones present. Null when it heard
 *  no name of the group and no "sab". */
export function attendanceHeard(text: string, people: Person[]): AttendanceHeard | null {
  const index = new NameIndex(people)
  const no = noWords()
  const everyone = hasAny(text, ALL)
  const absent = new Set<string>()
  const named = new Set<string>()
  for (const clause of clauses(text, index)) {
    const found = index.mentions(clause).map((m) => m.member.id)
    if (hasAny(clause, no)) found.forEach((id) => absent.add(id))
    else found.forEach((id) => named.add(id))
  }
  if (!everyone && named.size === 0 && absent.size === 0) return null
  // "Geeta aur Rekha nahi aayi" names only who is missing: everyone else came.
  const rest = everyone || named.size === 0
  const present = rest ? people.map((p) => p.id).filter((id) => !absent.has(id))
    : people.map((p) => p.id).filter((id) => named.has(id) && !absent.has(id))
  return { present, absent: [...absent], everyone }
}

const MONTH_WORDS = new Set(['mahine', 'mahina', 'mahino', 'maheene', 'mahinon', 'month', 'months', 'महीने', 'महीना', 'महीनों'])
const YEAR_WORDS = new Set(['saal', 'sal', 'varsh', 'year', 'साल', 'वर्ष'])
const FOR = /(?:ke\s+liye|ke\s+liya|के\s+लिए|के\s+लिये)/u
const PURPOSES: Array<[RegExp, string]> = [
  [/bhains|भैंस/u, 'bhains'], [/\bgaay|\bgai\b|गाय/u, 'gaay'], [/bakri|बकरी/u, 'bakri'], [/murgi|मुर्गी/u, 'murgi palan'],
  [/dukaan|dukan|दुकान/u, 'dukaan'], [/khet|kheti|खेत|खेती/u, 'kheti'], [/beej|बीज/u, 'beej'], [/khaad|खाद/u, 'khaad'],
  [/silai|सिलाई/u, 'silai'], [/machine|मशीन/u, 'machine'], [/padhai|पढ़ाई|पढाई|school|स्कूल/u, 'padhai'],
  [/ilaaj|ilaj|इलाज|dawai|दवाई/u, 'ilaaj'], [/shaadi|shadi|शादी/u, 'shaadi'], [/ghar|घर/u, 'ghar'],
]

export interface LoanHeard { member: string | null; amount: number | null; months: number | null; purpose: string }

/** A loan request in one breath. The months are the number said with "mahine" (or "saal", times
 *  12); the amount is the largest other number. The purpose is the words before "ke liye", or a
 *  known kind of work. Missing parts come back null for the screen to ask again. */
export function loanHeard(text: string, people: Person[]): LoanHeard {
  const index = new NameIndex(people)
  const member = index.mentions(text)[0]?.member.id ?? null
  let months: number | null = null
  let amount: number | null = null
  for (const piece of text.split(/[,।;]/u)) {           // a pause is a new number: "पंद्रह हज़ार, एक साल"
    const tokens = tokenize(piece)
    for (const s of findNumbers(tokens).spans) {
      const next = tokens[s.end + 1] ?? ''
      if (months === null && MONTH_WORDS.has(next) && s.value > 0 && s.value <= 60) months = s.value
      else if (months === null && YEAR_WORDS.has(next) && s.value > 0 && s.value <= 5) months = s.value * 12
      else if (s.value <= MAX_CASH && (amount === null || s.value > amount)) amount = s.value
    }
  }
  return { member, amount, months, purpose: purposeOf(text) }
}

const FILLER = new Set(['ka', 'ki', 'ke', 'ko', 'loan', 'lon', 'chahiye', 'kharcha', 'kharch', 'का', 'की', 'के', 'को',
  'लोन', 'चाहिए', 'खर्चा', 'खर्च'])

/** What for: the piece just before a "ke liye" that is not a duration or a number; else a known kind of work. */
function purposeOf(text: string): string {
  const segments = text.split(FOR)
  for (const segment of segments.slice(0, -1)) {
    const piece = segment.split(/[,।;]/u).pop() ?? ''
    const words = tokenize(piece)
    if (words.some((w) => MONTH_WORDS.has(w) || YEAR_WORDS.has(w)) || findNumbers(words).spans.length) continue
    const kept = piece.split(/\s+/u).filter((w) => w && !FILLER.has(w.toLowerCase()))
    if (kept.length) return kept.slice(-2).join(' ')
  }
  return PURPOSES.find(([re]) => re.test(text.toLowerCase()))?.[1] ?? ''
}

export type MoneyKind = 'bank_deposit' | 'bank_withdrawal' | 'vo_repayment' | 'expense' | 'grant'

export interface MoneyHeard { kind: MoneyKind | null; amount: number | null; purpose: string }

/** The group's own money in one sentence: what kind (bank deposit or withdrawal, VO instalment,
 *  an expense, a grant) and how much. */
export function moneyHeard(text: string): MoneyHeard {
  const t = text.toLowerCase()
  const bank = /bank|बैंक/u.test(t)
  let kind: MoneyKind | null = null
  if (/\bvo\b|वीओ|ग्राम संगठन|gram sangathan/u.test(t) && /kisht|kist|किस्त|lauta|लौटा|repay|bhara|भरा|diye|दिए|दिये/u.test(t)) kind = 'vo_repayment'
  else if (bank && /nikal|निकाल|withdraw/u.test(t)) kind = 'bank_withdrawal'
  else if (bank && /jama|जमा|deposit|daale|dale|डाले/u.test(t)) kind = 'bank_deposit'
  else if (/kharch|खर्च|expense/u.test(t)) kind = 'expense'
  else if (/anudan|anudaan|अनुदान|grant|fund\s+mila|फंड\s+मिला|revolving/u.test(t)) kind = 'grant'
  const { spans } = findNumbers(tokenize(text))
  const amount = spans.map((s) => s.value).filter((v) => v > 0 && v <= MAX_CASH).sort((a, b) => b - a)[0] ?? null
  return { kind, amount, purpose: kind === 'expense' || kind === 'grant' ? purposeOf(text) : '' }
}

export type MeetingPlace = 'attendance' | 'meeting_loan' | 'group_money' | 'turn' | 'meeting'

const HAAZRI = /haazri|hazri|haziri|haajri|hajri|haazir|hazir|attendance|absent|present|हाज़िरी|हाजिरी|हाज़री|हाजरी|हाज़िर|हाजिर|गैरहाज़िर|गैरहाजिर|ग़ैरहाज़िर/u
const CAME = /(?:नहीं|नही|nahi|nahin|nai)\s*(?:आई|आयी|आईं|aayi|ayi|aai|aayin)|(?:सब|sab|sabhi|सभी)\s*(?:आई|आयी|आ गई|aayi|ayi|aai|aa gayi)|कौन\s*कौन\s*आ|kaun\s*kaun\s*aa/u
const LOAN = /loan|lon\b|karz|karza|udhaar|udhar|लोन|कर्ज|क़र्ज़|कर्ज़|उधार/u
const ASKED = /chahiye|chaahiye|maang|mang|arzi|dena|de do|dijiye|lena|चाहिए|माँग|मांग|अर्ज़ी|अर्जी|देना|दे दो|दीजिए|लेना/u
const SOMEONE = /\b(?:ko|ne)\b|को|ने/u
const SELF = /\b(?:mujhe|mujhko|mera|meri|mere)\b|मुझे|मुझको|मेरा|मेरी|मेरे/u
const TURN = /baari|bari\b|turn|बारी/u
const START = /(?:meeting|baithak|मीटिंग|बैठक).*(?:shuru|start|chalu|kholo|शुरू|चालू|खोलो)|(?:shuru|start|शुरू).*(?:meeting|baithak|मीटिंग|बैठक)/u
const GROUP_WORD = /samooh|samuh|group|समूह/u

/** A meeting step said in one sentence, told apart by its words alone (no names needed, no network):
 *  the haazri, a member's loan request, the group's own money, someone's turn, or starting the
 *  meeting. The step's own screen then reads the same sentence, names and amounts, and asks "haan". */
export function meetingCommand(text: string): MeetingPlace | null {
  const t = text.toLowerCase()
  if (!t.trim()) return null
  if (HAAZRI.test(t) || CAME.test(t)) return 'attendance'
  const money = moneyHeard(text).kind
  if (money && (money !== 'expense' || GROUP_WORD.test(t))) return 'group_money'
  if (LOAN.test(t) && ASKED.test(t) && SOMEONE.test(t) && !SELF.test(t)) return 'meeting_loan'
  if (TURN.test(t)) return 'turn'
  if (START.test(t)) return 'meeting'
  return null
}
