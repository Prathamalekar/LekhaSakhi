import { describe, expect, it } from 'vitest'
import { voiceScore } from './speaker'

const v = (name: string, localService: boolean, lang = 'hi-IN') => ({ name, lang, localService })

describe('Hindi voice ranking', () => {
  it('prefers Google हिन्दी over the basic on-device voice Chrome lists first', () => {
    const voices = [v('Lekha', true), v('Google हिन्दी', false)]
    const best = [...voices].sort((a, b) => voiceScore(b) - voiceScore(a))[0]
    expect(best.name).toBe('Google हिन्दी')
  })

  it('prefers an Enhanced or Premium voice over the basic one when offline', () => {
    const voices = [v('Lekha', true), v('Lekha (Enhanced)', true)]
    const best = [...voices].sort((a, b) => voiceScore(b) - voiceScore(a))[0]
    expect(best.name).toBe('Lekha (Enhanced)')
  })

  it('ranks hi-IN above other Hindi variants with the same quality', () => {
    expect(voiceScore(v('Voice', true, 'hi-IN'))).toBeGreaterThan(voiceScore(v('Voice', true, 'hi')))
  })
})
