import { describe, expect, it } from 'vitest'
import type { Agenda } from '../store/types'
import { duesTotal, groupMoneyBody } from './meetingExtras'

const dues = (total: number) => ({ member_id: 'M', savings: 0, voluntary: 0, interest: 0, instalment: 0, fines: 0, arrears: 0,
  total, paid: {}, left: total })
const line = { speak: 'x', show: 'x' }

describe('the agenda', () => {
  it('adds up each member’s own total and nothing else', () => {
    const items = [
      { kind: 'dues', line, member_id: 'A', dues: dues(150) },
      { kind: 'dues', line, member_id: 'B', dues: dues(600) },
      { kind: 'request', line, member_id: 'A' },
      { kind: 'group_due', line },
    ] as Agenda['items']
    expect(duesTotal(items)).toBe(750)
  })
})

describe('group money', () => {
  it('needs whole rupees, and a purpose for a grant, receipt or expense', () => {
    expect(groupMoneyBody('expense', '120', '', '', '')).toBeNull()
    expect(groupMoneyBody('expense', '12.5', 'pen', '', '')).toBeNull()
    expect(groupMoneyBody('expense', '0', 'pen', '', '')).toBeNull()
    expect(groupMoneyBody('expense', '120', ' register ', '', '')).toEqual(
      { kind: 'expense', amount: 120, interest: 0, mode: 'cash', institution: '', reference: '', purpose: 'register' })
  })
  it('a VO repayment carries whom and the interest in it; other kinds carry neither', () => {
    expect(groupMoneyBody('vo_repayment', '3000', '', 'VO', '250')).toMatchObject({ institution: 'VO', interest: 250, purpose: '' })
    expect(groupMoneyBody('vo_repayment', '3000', '', 'VO', 'x')).toBeNull()
    expect(groupMoneyBody('bank_deposit', '12000', 'ignored', 'VO', '9')).toMatchObject({ institution: '', interest: 0, purpose: '' })
  })
})
