import { describe, expect, it } from 'vitest'
import type { LoanDetail, Position } from '../store/types'
import { joined, khataFigures, loanLines, nextInstalment, openingLoan } from './myBooks'

const position = (over: Partial<Position> = {}): Position =>
  ({ savings: { voluntary: 300, compulsory: 1200 }, savings_total: 1500, loan: 5000, interest_due: 50, fines_due: 0, dividend: 0, ...over }) as Position

const loan = (over: Partial<LoanDetail> = {}): LoanDetail => ({
  id: 'L1', status: 'active', amount: 6000, outstanding: 5000,
  overdue: { amount: 0, bucket: 'current', days_late: 0, instalments: 0, interest: 0, principal: 0 },
  current: [
    { number: 1, due_on: '2026-11-11', principal: 1000, interest: 60, paid_principal: 1000, paid_interest: 60 },
    { number: 2, due_on: '2026-12-11', principal: 1000, interest: 50, paid_principal: 400, paid_interest: 50 },
    { number: 3, due_on: '2027-01-11', principal: 1000, interest: 40, paid_principal: 0, paid_interest: 0 },
  ],
  ...over,
}) as LoanDetail

describe('her khata', () => {
  it('compulsory savings first, then voluntary, then only what is owed', () => {
    const f = khataFigures(position())
    expect(f.map((x) => [x.key, x.amount])).toEqual([['savings_compulsory', 1200], ['savings_voluntary', 300], ['interest_due', 50]])
    expect(f[0].line.show).toBe('Zaroori bachat ₹1,200.')
    expect(f[0].line.speak).toBe('ज़रूरी बचत एक हज़ार दो सौ रुपये।')
  })
})

describe('her loan', () => {
  it('the next instalment is the first not paid in full, with only what is left of it', () => {
    const next = nextInstalment(loan())
    expect(next).toMatchObject({ number: 2, dueOn: '2026-12-11', amount: 600 })
    expect(next?.line.show).toBe('Agli kisht 11 Dec ko, ₹600.')
  })

  it('a closed or fully paid loan has none; a late one says how late', () => {
    expect(nextInstalment(loan({ status: 'closed' }))).toBeNull()
    const late = loanLines(loan({ overdue: { amount: 1060, bucket: '1-30', days_late: 12, instalments: 1, interest: 60, principal: 1000 } }))
    expect(joined(late).show).toBe('Is loan mein ₹5,000 baaki hai. Agli kisht 11 Dec ko, ₹600. 12 din der, ₹1,060 bakaaya.')
    const paid = loan({ current: [{ number: 1, due_on: '2026-11-11', principal: 1000, interest: 60, paid_principal: 1000, paid_interest: 60 }] })
    expect(loanLines(paid).map((l) => l.show)).toContain('Is loan ki koi kisht baaki nahi.')
  })
})

describe('a loan from the paper books', () => {
  it('is what her khata says is left beyond the loans the app knows', () => {
    expect(openingLoan(5000, [])).toMatchObject({ amount: 5000 })
    expect(openingLoan(5000, [])?.line.show).toBe('Purane hisaab ka loan: ₹5,000 baaki. Iski kishtein abhi app mein nahi hain.')
    expect(openingLoan(5000, [loan()])).toBeNull()
    expect(openingLoan(7000, [loan(), loan({ status: 'closed' })])).toMatchObject({ amount: 2000 })
  })
})
