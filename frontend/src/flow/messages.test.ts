import { describe, expect, it } from 'vitest'
import { CHANNELS, REMIND_HOURS, hourLabel, wordsOf } from './messages'

describe('message choices', () => {
  it('offers only the hours outside quiet hours, 8 in the morning to 8 at night', () => {
    expect(REMIND_HOURS[0]).toBe(8)
    expect(REMIND_HOURS.at(-1)).toBe(20)
    expect(REMIND_HOURS).toHaveLength(13)
  })

  it('reads an hour as she would say it, like the server', () => {
    expect([8, 12, 13, 15, 16, 20].map(hourLabel)).toEqual(
      ['Subah 8 baje', 'Dopahar 12 baje', 'Dopahar 1 baje', 'Dopahar 3 baje', 'Shaam 4 baje', 'Shaam 8 baje'])
  })

  it('has a written message, a voice note and none', () => {
    expect(CHANNELS.map(([c]) => c)).toEqual(['whatsapp', 'voice_note', 'none'])
  })

  it('takes the first thing heard', () => {
    expect(wordsOf([{ text: ' ' }, { text: 'awaaz wala' }, { text: 'awaz' }])).toBe('awaaz wala')
    expect(wordsOf([])).toBe('')
  })
})
