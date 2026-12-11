// Short answers: yes or no, which amount is wrong, a balance question, one amount. A port of
// backend/app/voice/parse/intents.py. Each runs only when the app waits for that kind of answer,
// so "haan" is never read as an amount and "पाँच सौ" never as a yes.
import { fieldOf, MAX_AMOUNT, type Field } from './amounts'
import { language } from '../preferences'
import { lexiconWords, tokenize, wordSet } from './normalize'
import { findNumbers } from './numbers'

export const MAX_CASH = 10_00_000     // the cash count is a whole meeting's money

type AnswerKey = 'yes' | 'no' | 'negatable' | 'unsure'
const PACKS = import.meta.glob<Partial<Record<AnswerKey, string>>>('../lang/*/lexicon.json', { eager: true, import: 'default' })
const answerSets = new Map<string, Set<string>>()

/** Hindi's words, and her language's too when she speaks another ("हो", "नाही"): she may answer in either. */
function answerWords(key: AnswerKey, lang: string): Set<string> {
  const id = `${lang}:${key}`
  let set = answerSets.get(id)
  if (!set) {
    const hindi = key === 'unsure' ? wordSet('पता|pata') : lexiconWords(key)   // "पता नहीं": "I don't know"
    const extra = lang === 'hi' ? undefined : PACKS[`../lang/${lang}/lexicon.json`]?.[key]
    set = extra ? new Set([...hindi, ...wordSet(extra)]) : hindi
    answerSets.set(id, set)
  }
  return set
}

/** 'haan', 'हाँ जी', 'theek hai' -> yes; 'nahi', 'जी नहीं', 'सही नहीं है' -> no; both or neither -> null.
 *  In Marathi (her language unless `lang` says) also 'हो', 'होय' -> yes; 'नाही', 'नको', 'बरोबर नाही' -> no. */
export function yesNo(text: string, lang: string = language()): 'yes' | 'no' | null {
  let tokens = tokenize(text)
  const yesWords = answerWords('yes', lang), noWords = answerWords('no', lang)
  // "पता नहीं" / "माहीत नाही" means "I don't know", not "no": ask again.
  const unsure = answerWords('unsure', lang)
  if (tokens.some((t, i) => unsure.has(t) && i + 1 < tokens.length && noWords.has(tokens[i + 1]))) return null
  const honorific = lexiconWords('honorific')
  if (tokens.length > 1) {
    const kept = tokens.filter((t) => !honorific.has(t))
    tokens = kept.length ? kept : tokens.slice(0, 1)           // जी counts only on its own
  }
  const yes = tokens.flatMap((t, i) => (yesWords.has(t) ? [i] : []))
  const no = tokens.flatMap((t, i) => (noWords.has(t) ? [i] : []))
  if (yes.length && no.length) {
    // "सही नहीं" / "ठीक नहीं" / "बरोबर नाही" = "not right"; "हाँ नहीं" stays unclear.
    const negatable = answerWords('negatable', lang)
    return yes.some((y) => no.some((n) => n === y + 1 && negatable.has(tokens[y]))) ? 'no' : null
  }
  if (yes.length) return 'yes'
  if (no.length) return 'no'
  return null
}

/** 'kisht' -> repayment, 'बचत' -> savings, 'जुर्माना' -> fine. Two different fields -> null. */
export function whichField(text: string): Field | null {
  const fields = new Set(tokenize(text).map(fieldOf).filter((f): f is Field => f !== null))
  return fields.size === 1 ? [...fields][0] : null
}

/** 'मेरा कितना जमा है?' -> savings; 'मेरा बाकी बताओ' -> loan. */
export function balanceQuestion(text: string): 'loan' | 'savings' | null {
  const tokens = new Set(tokenize(text))
  const loan = [...lexiconWords('balance_loan')].some((w) => tokens.has(w))
  const savings = [...lexiconWords('balance_savings')].some((w) => tokens.has(w))
  if (loan && !savings) return 'loan'
  if (savings && !loan) return 'savings'
  return null
}

/** A single spoken amount: the corrected value, or with cashCount the treasurer's count. */
export function oneAmount(text: string, maximum = MAX_AMOUNT): number | null {
  const { spans, warnings } = findNumbers(tokenize(text))
  if (spans.length !== 1 || warnings.length || spans[0].value > maximum) return null
  return spans[0].value
}

export const cashCount = (text: string) => oneAmount(text, MAX_CASH)

/** Notes read-back: 'हटा दो' -> remove; 'सही करो' / 'बदलो' -> correct. Both or neither -> null. */
export function notesAction(text: string): 'remove' | 'correct' | null {
  const tokens = new Set(tokenize(text))
  const remove = [...lexiconWords('notes_remove')].some((w) => tokens.has(w))
  const correct = [...lexiconWords('notes_correct')].some((w) => tokens.has(w))
  if (remove && !correct) return 'remove'
  if (correct && !remove) return 'correct'
  return null
}
