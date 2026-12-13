import { describe, expect, it, vi } from 'vitest'
import en from './en.json'
import hi from './hi.json'
import { Translator } from '.'

describe('Translator', () => {
  const make = () => new Translator([
    { code: 'en', name: 'English', words: { 'Sadasya': 'Members', '{0} didi': '{0} members' } },
    { code: 'hi', name: 'हिंदी', words: { 'Sadasya': 'सदस्य', '{0} didi': '{0} दीदी' } },
  ], 'en')

  it('shows the text in the language picked, and switches', () => {
    const tr = make()
    expect(tr.t('Sadasya')).toBe('Members')
    const heard = vi.fn()
    tr.subscribe(heard)
    tr.setLanguage('hi')
    expect(heard).toHaveBeenCalledOnce()
    expect(tr.t('Sadasya')).toBe('सदस्य')
  })

  it('fills the values and keeps a missing text as written', () => {
    const tr = make()
    expect(tr.t('{0} didi', 12)).toBe('12 members')
    expect(tr.t('Kuch naya')).toBe('Kuch naya')
    expect(tr.t('Nayi {0}', 'baat')).toBe('Nayi baat')
  })

  it('ignores a language it has no file for', () => {
    const tr = make()
    tr.setLanguage('mr')
    expect(tr.language).toBe('en')
    expect(new Translator(make().available, 'mr').language).toBe('en')
  })

  it('has every English text in Hindi too, with the same blanks', () => {
    const blanks = (s: string) => (s.match(/\{\d+\}/g) ?? []).sort().join()
    const enWords: Record<string, string> = en
    const hiWords: Record<string, string> = hi
    expect(Object.keys(hiWords).sort()).toEqual(Object.keys(enWords).sort())
    for (const key of Object.keys(enWords)) {
      expect(blanks(enWords[key]), key).toBe(blanks(key))
      expect(blanks(hiWords[key]), key).toBe(blanks(key))
    }
  })
})
