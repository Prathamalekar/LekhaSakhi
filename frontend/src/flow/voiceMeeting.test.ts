import { describe, expect, it } from 'vitest'
import { personOf } from '../voice/parse/names'
import { attendanceHeard, loanHeard, moneyHeard } from './voiceMeeting'

const people = [
  personOf({ id: 'sunita', name_roman: 'Sunita', name_devanagari: 'सुनीता' }),
  personOf({ id: 'anita', name_roman: 'Anita', name_devanagari: 'अनीता' }),
  personOf({ id: 'geeta', name_roman: 'Geeta', name_devanagari: 'गीता' }),
  personOf({ id: 'rekha', name_roman: 'Rekha', name_devanagari: 'रेखा' }),
]

describe('attendance by voice', () => {
  it('"sab aayi hain" is everyone, less whoever is named with nahi', () => {
    expect(attendanceHeard('sab aayi hain', people)).toEqual({ present: ['sunita', 'anita', 'geeta', 'rekha'], absent: [], everyone: true })
    expect(attendanceHeard('सब आई हैं, सिर्फ गीता नहीं आई', people)?.present).toEqual(['sunita', 'anita', 'rekha'])
    expect(attendanceHeard('sab aaye lekin Geeta aur Rekha beemar hain', people)?.absent).toEqual(['geeta', 'rekha'])
  })
  it('names alone are the ones who came', () => {
    expect(attendanceHeard('Sunita, Anita aur Rekha aayi hain', people)?.present).toEqual(['sunita', 'anita', 'rekha'])
  })
  it('nothing it can use is null', () => {
    expect(attendanceHeard('haan ji', people)).toBeNull()
  })
})

describe('a loan request by voice', () => {
  it('who, how much, how many months and what for, in one breath', () => {
    expect(loanHeard('Sunita ko das hazaar ka loan chahiye, chhe mahine ke liye, bhains ke liye', people))
      .toEqual({ member: 'sunita', amount: 10000, months: 6, purpose: 'bhains' })
    expect(loanHeard('गीता को पंद्रह हज़ार, एक साल, दुकान के लिए', people))
      .toEqual({ member: 'geeta', amount: 15000, months: 12, purpose: 'दुकान' })
  })
  it('what it did not hear stays empty, for the screen to ask', () => {
    expect(loanHeard('das hazaar chahiye', people)).toEqual({ member: null, amount: 10000, months: null, purpose: '' })
  })
})

describe('group money by voice', () => {
  it('knows a bank deposit, a withdrawal, the VO instalment, an expense and a grant', () => {
    expect(moneyHeard('do hazaar bank mein jama kiye')).toEqual({ kind: 'bank_deposit', amount: 2000, purpose: '' })
    expect(moneyHeard('बैंक से पाँच हज़ार निकाले')).toEqual({ kind: 'bank_withdrawal', amount: 5000, purpose: '' })
    expect(moneyHeard('VO ko teen hazaar ki kisht di')).toMatchObject({ kind: 'vo_repayment', amount: 3000 })
    expect(moneyHeard('teen sau ka kharcha, register ke liye')).toEqual({ kind: 'expense', amount: 300, purpose: 'register' })
    expect(moneyHeard('dus hazaar ka revolving fund mila')).toMatchObject({ kind: 'grant', amount: 10000 })
  })
  it('an unknown kind is null, the amount still heard', () => {
    expect(moneyHeard('paanch sau rupaye')).toEqual({ kind: null, amount: 500, purpose: '' })
  })
})
