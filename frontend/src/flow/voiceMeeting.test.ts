import { describe, expect, it } from 'vitest'
import { personOf } from '../voice/parse/names'
import { attendanceHeard, loanHeard, meetingCommand, moneyHeard } from './voiceMeeting'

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
  it('understands it said in English too', () => {
    expect(attendanceHeard('All present except Geeta, she did not come', people)?.absent).toEqual(['geeta'])
    expect(attendanceHeard('everyone came', people)?.present).toHaveLength(4)
  })
  it('names alone are the ones who came', () => {
    expect(attendanceHeard('Sunita, Anita aur Rekha aayi hain', people)?.present).toEqual(['sunita', 'anita', 'rekha'])
  })
  it('naming only who did not come means everyone else came', () => {
    expect(attendanceHeard('geeta aur rekha nahi aayi hai unki meeting me haazri mat lagao', people))
      .toEqual({ present: ['sunita', 'anita'], absent: ['geeta', 'rekha'], everyone: false })
  })
  it('nothing it can use is null, and so are names not in the group', () => {
    expect(attendanceHeard('haan ji', people)).toBeNull()
    expect(attendanceHeard('Kamla aur Pushpa nahi aayi', people)).toBeNull()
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

describe('a meeting step said to Sakhi', () => {
  it('tells the steps apart by their words alone', () => {
    expect(meetingCommand('geeta aur rekha nhi aayi hai unki meeting me haazri mat lagayo')).toBe('attendance')
    expect(meetingCommand('सब आई हैं')).toBe('attendance')
    expect(meetingCommand('गीता नहीं आई')).toBe('attendance')
    expect(meetingCommand('Sunita ko das hazaar ka loan chahiye')).toBe('meeting_loan')
    expect(meetingCommand('do hazaar bank mein jama kiye')).toBe('group_money')
    expect(meetingCommand('VO ki kisht bhari 3000')).toBe('group_money')
    expect(meetingCommand('Sita ki baari')).toBe('turn')
    expect(meetingCommand('meeting shuru karo')).toBe('meeting')
  })
  it('leaves her own questions to Sakhi', () => {
    expect(meetingCommand('mujhe loan chahiye')).toBeNull()
    expect(meetingCommand('meri bachat kitni hai')).toBeNull()
    expect(meetingCommand('aaj ki kamaai aur kharcha likho')).toBeNull()
    expect(meetingCommand('mera loan kitna baaki hai')).toBeNull()
  })
})
