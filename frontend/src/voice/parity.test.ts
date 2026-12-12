/// <reference types="node" />
// A3's "done when" (docs/ANDROID_APP.md, section 9): the phone's parser and read-back give exactly
// the server's answers. The server writes them (`python -m app.voice.phone_fixtures`) into
// backend/tests/fixtures/voice/hi/{parse,readback}.json; the corpus must also pass at 0.95 a category.
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'
import { parseAmounts, parseBest, type AmountsResult } from './parse/amounts'
import { classifyIntent } from './parse/classify'
import { balanceQuestion, cashCount, notesAction, oneAmount, whichField, yesNo } from './parse/intents'
import { devanagariToRoman, matchMember, NameIndex, nameKey, romanToDevanagari, type Person } from './parse/names'
import { tokenize } from './parse/normalize'
import { findNumbers, parseNumber } from './parse/numbers'
import { dateLine, duesLine, formatRupees, groupMoneyLine, heardAmounts, readBack, readBackRequest, toWords, type GroupMoneyKind } from './readback'
import { amountsAnswer } from './understand'

const FIXTURES = resolve(__dirname, '../../../backend/tests/fixtures/voice/hi')
const load = (name: string) => JSON.parse(readFileSync(resolve(FIXTURES, name), 'utf8'))
const parse = load('parse.json')
const readback = load('readback.json')
const corpus = load('corpus.json')

const people: Person[] = parse.members
const index = new NameIndex(people)
const aliases = people.map((p) => [p.name_devanagari, p.name_roman, ...p.aliases])

/** Every case that gives another answer, so one run shows them all. */
function differences<T>(cases: T[], check: (c: T) => [unknown, unknown]): Array<[unknown, unknown]> {
  return cases.map(check).filter(([ours, theirs]) => JSON.stringify(ours) !== JSON.stringify(theirs))
}

const amounts = (r: AmountsResult) => ({ kind: r.kind, total: r.total, warnings: r.warnings, transcript: r.transcript,
  savings: r.savings, repayment: r.repayment, fine: r.fine, voluntary: r.voluntary, other: r.other })

describe('the phone parses as the server does', () => {
  type Case = Record<string, unknown> & { text: string }
  const cases: Case[] = parse.cases

  it.each([
    ['tokens', (c: Case) => tokenize(c.text)],
    ['numbers', (c: Case) => { const r = findNumbers(tokenize(c.text)); return { spans: r.spans.map((s) => [s.value, s.start, s.end]), warnings: r.warnings } }],
    ['number', (c: Case) => parseNumber(c.text)],
    ['amounts', (c: Case) => amounts(parseAmounts(c.text, aliases))],
    ['yes_no', (c: Case) => yesNo(c.text)],
    ['field', (c: Case) => whichField(c.text)],
    ['balance', (c: Case) => balanceQuestion(c.text)],
    ['one_amount', (c: Case) => oneAmount(c.text)],
    ['cash_count', (c: Case) => cashCount(c.text)],
    ['notes_action', (c: Case) => notesAction(c.text)],
    ['intent', (c: Case) => ({ none: classifyIntent(c.text), confirm: classifyIntent(c.text, 'confirm'), turn: classifyIntent(c.text, 'turn') })],
    ['member', (c: Case) => { const m = matchMember(c.text, index); return { name: m.member?.id ?? null, confidence: m.confidence, candidates: m.candidates.map((p) => p.id), heard: m.heard } }],
    ['name_key', (c: Case) => nameKey(c.text)],
  ] as const)('%s, for every sentence', (field, ours) => {
    expect(differences(cases, (c) => [[c.text, ours(c)], [c.text, c[field]]])).toEqual([])
  })

  it('the best of several guesses', () => {
    type Best = { alternatives: Array<[string, number]>; best: unknown }
    expect(differences(parse.best as Best[], (b) => [
      amounts(parseBest(b.alternatives.map(([text, confidence]) => ({ text, confidence })), aliases)), b.best])).toEqual([])
  })

  it('her turn: the rules applied and the line read back', () => {
    type Turn = { text: string; confidence: number; name: [string, string]; balance: { loan_principal: number; interest_now: number };
      rules: { savings_per_meeting: number }; out: Record<string, unknown> }
    expect(differences(parse.turns as Turn[], (t) => {
      const r = parseBest(t.text ? [{ text: t.text, confidence: t.confidence }] : [], aliases)
      return [[t.text, amountsAnswer(r, t.name, t.balance, t.rules)], [t.text, t.out]]
    })).toEqual([])
  })

  it('reaches 0.95 in each category of the corpus, as the server must', () => {
    const right: Record<string, (item: unknown[]) => boolean> = {
      numbers: ([text, value]) => parseNumber(text as string) === value,
      fractions: ([text, value]) => parseNumber(text as string) === value,
      amounts: ([text, kind, want]) => {
        const r = parseAmounts(text as string)
        if (r.kind !== kind) return false
        if (kind !== 'clear') return true
        const got = Object.fromEntries(Object.entries(amounts(r)).filter(([k, v]) => ['savings', 'repayment', 'fine', 'voluntary', 'other'].includes(k) && v !== null))
        return JSON.stringify(got, Object.keys(got).sort()) === JSON.stringify(want, Object.keys(want as object).sort())
      },
      names: ([text, name]) => (matchMember(text as string, index).member?.name_roman ?? null) === name,
      intents: ([text, waiting, intent]) => classifyIntent(text as string, waiting as 'confirm' | 'turn' | null) === intent,
    }
    for (const [category, check] of Object.entries(right)) {
      const items = corpus[category] as unknown[][]
      const accuracy = items.filter(check).length / items.length
      expect(accuracy, category).toBeGreaterThanOrEqual(0.95)
    }
  })
})

describe('the phone reads back as the server does', () => {
  it('number words, rupees and dates', () => {
    expect(differences(readback.words as Array<[number, string, string]>, ([n, dev, roman]) =>
      [[n, toWords(n), toWords(n, { roman: true })], [n, dev, roman]])).toEqual([])
    expect(differences(readback.rupees as Array<[number, string]>, ([n, shown]) => [formatRupees(n), shown])).toEqual([])
    expect(differences(readback.dates as Array<[string, unknown]>, ([d, line]) => [dateLine(d), line])).toEqual([])
  })

  it('what was heard, the read-back and a request, word for word', () => {
    type N = number | null
    expect(differences(readback.heard as Array<[[N, N, N, N], unknown]>, ([[s, r, f, t], line]) => [heardAmounts(s, r, f, t), line])).toEqual([])
    expect(differences(readback.read_back as Array<[[string, string], [N, N, N], N, unknown]>, ([name, [s, r, f], v, line]) =>
      [readBack(name, s, r, f, v), line])).toEqual([])
    expect(differences(readback.request as Array<[[string, string], 'loan' | 'withdrawal', number, unknown]>, ([name, kind, amount, line]) =>
      [readBackRequest(name, kind, amount), line])).toEqual([])
    expect(differences(readback.group_money as Array<[GroupMoneyKind, number, { purpose?: string; institution?: string; interest?: number }, unknown]>,
      ([kind, amount, extra, line]) => [groupMoneyLine(kind, amount, extra), line])).toEqual([])
  })

  it('what she owes, as the turn opens', () => {
    type D = { savings: number; instalment: number; fines: number; arrears: number }
    expect(differences(readback.dues as Array<[[string, string], D, unknown]>, ([name, d, line]) => [duesLine(name, d), line])).toEqual([])
  })

  it('names between the scripts', () => {
    expect(differences(readback.roman_to_devanagari as Array<[string, string]>, ([w, dev]) => [romanToDevanagari(w), dev])).toEqual([])
    expect(differences(readback.devanagari_to_roman as Array<[string, string]>, ([w, roman]) => [devanagariToRoman(w), roman])).toEqual([])
  })
})
