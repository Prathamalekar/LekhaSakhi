// Every language the server has a pack for: the phone says its numbers word for word as the server
// does (backend/tests/fixtures/voice/<lang>/readback.json, written by python -m app.voice.phone_fixtures).
import { existsSync, readdirSync, readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setLanguage } from './preferences'
import { yesNo } from './parse/intents'
import { dateLine, phoneLanguages, say, speakingLanguage, toWords } from './readback'

const FIXTURES = resolve(__dirname, '../../../backend/tests/fixtures/voice')
const LANGS = readdirSync(FIXTURES).filter((l) => existsSync(resolve(FIXTURES, l, 'readback.json')))

describe('number words in every language', () => {
  it('has the Marathi fixture', () => expect(LANGS).toContain('mr'))

  for (const lang of LANGS) {
    it(`says ${lang} numbers as the server does`, () => {
      const { words } = JSON.parse(readFileSync(resolve(FIXTURES, lang, 'readback.json'), 'utf8')) as { words: [number, string, string][] }
      const wrong = words.filter(([n, dev, roman]) => toWords(n, { lang }) !== dev || toWords(n, { lang, roman: true }) !== roman)
      expect(wrong).toEqual([])
    })

    it(`hears ${lang} yes and no as the server does`, () => {
      const { yes_no: answers = [] } = JSON.parse(readFileSync(resolve(FIXTURES, lang, 'readback.json'), 'utf8')) as { yes_no?: [string, string | null][] }
      const wrong = answers.filter(([text, want]) => yesNo(text, lang) !== want).map(([text, want]) => [text, want, yesNo(text, lang)])
      expect(wrong).toEqual([])
    })
  }

  it('hears Hindi alone as before when her language is Hindi', () => {
    expect([yesNo('हो', 'hi'), yesNo('नाही', 'hi'), yesNo('नहीं हो पाया', 'hi'), yesNo('हाँ', 'hi')]).toEqual([null, null, 'no', 'yes'])
  })
})

describe('her language', () => {
  beforeEach(() => {
    const kept = new Map<string, string>()
    vi.stubGlobal('localStorage', { getItem: (k: string) => kept.get(k) ?? null, setItem: (k: string, v: string) => kept.set(k, v) })
  })
  afterEach(() => vi.unstubAllGlobals())

  it('speaks Hindi until the phone has her language\'s phrases', () => {
    setLanguage('mr')
    const ready = phoneLanguages().includes('mr')
    expect(speakingLanguage()).toBe(ready ? 'mr' : 'hi')
    if (!ready) expect(say('me_voice_sample')).toEqual((setLanguage('hi'), say('me_voice_sample')))
  })

  it('always has Hindi', () => expect(phoneLanguages()).toContain('hi'))

  it('says dates in her language as the server does', () => {
    for (const lang of LANGS.filter((l) => phoneLanguages().includes(l))) {
      setLanguage(lang as 'hi' | 'mr')
      const { dates = [] } = JSON.parse(readFileSync(resolve(FIXTURES, lang, 'readback.json'), 'utf8')) as { dates?: [string, unknown][] }
      expect(dates.map(([day]) => [day, dateLine(day)])).toEqual(dates)
    }
  })
})
