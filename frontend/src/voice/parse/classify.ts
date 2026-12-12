// classifyIntent: what she wants, from her words and what the app was waiting for. A port of
// backend/app/voice/parse/classify.py: rules only, each intent's words in the lexicon's "intents".
import { fieldOf } from './amounts'
import { whichField, yesNo } from './intents'
import { lexicon, normalizeText } from './normalize'
import { findNumbers } from './numbers'

export const INTENTS = ['payment', 'yes', 'no', 'correction', 'question', 'loan', 'withdrawal', 'goal', 'complaint', 'help'] as const
export type Intent = typeof INTENTS[number]
/** What the app waited for: 'confirm' after a read-back, 'turn' when it asked for her money. */
export type WaitingFor = 'confirm' | 'turn' | null

let phrases: Map<string, string[][]> | null = null
function intentPhrases(): Map<string, string[][]> {
  phrases ??= new Map(Object.entries(lexicon().intents).map(([name, entry]) => [name,
    entry.split('|').filter((w) => w.trim()).map((w) => normalizeText(w).split(' ').filter(Boolean))]))
  return phrases
}

/** Does any of the intent's entries appear as words in a row ("समझ नहीं")? */
function has(tokens: string[], name: string): boolean {
  for (const words of intentPhrases().get(name) ?? []) {
    const n = words.length
    if (!n) continue
    for (let i = 0; i + n <= tokens.length; i++) {
      if (words.every((w, j) => tokens[i + j] === w)) return true
    }
  }
  return false
}

/** Text and what the app waited for -> an intent, or null when the words do not decide it. */
export function classifyIntent(text: string, waiting: WaitingFor = null): Intent | null {
  const tokens = normalizeText(text).split(' ').filter(Boolean)
  if (!tokens.length) return null
  const answer = yesNo(text)
  if (waiting === 'confirm') {
    if (has(tokens, 'correction') || (answer === 'no' && whichField(text))) return 'correction'
    if (answer) return answer
  }
  if (has(tokens, 'complaint')) return 'complaint'
  if (has(tokens, 'help')) return 'help'
  if (has(tokens, 'withdrawal')) return 'withdrawal'
  if (has(tokens, 'loan') && has(tokens, 'request')) return 'loan'
  if (has(tokens, 'goal')) return 'goal'
  if (has(tokens, 'question') || text.trimEnd().endsWith('?')) return 'question'
  const { spans } = findNumbers(tokens)
  if (spans.length && (waiting === 'turn' || tokens.some((t) => fieldOf(t)))) return 'payment'
  if (has(tokens, 'correction')) return 'correction'
  return answer
}
