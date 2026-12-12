import { describe, expect, it } from 'vitest'
import { emptyLine, problem, rows } from './cutoff'

describe('the cut-off sheet on the screen', () => {
  it('sends only members with savings or a loan, and works out what is still owed', () => {
    const asha = { ...emptyLine('m1'), compulsory: '1200', voluntary: '300' }
    const bina = { ...emptyLine('m2'), hasLoan: true, disbursedOn: '2026-06-01', amount: '10000', repaid: '4000',
      overdue: '500', rate: '2', instalments: '10', purpose: ' silai ' }
    expect(rows([asha, bina, emptyLine('m3')])).toEqual([
      { member_id: 'm1', savings: { compulsory: 1200, voluntary: 300 }, loans: [] },
      { member_id: 'm2', savings: {}, loans: [{ disbursed_on: '2026-06-01', amount: 10000, repaid: 4000, outstanding: 6000,
        overdue: 500, rate_percent_per_month: 2, instalments: 10, purpose: 'silai' }] },
    ])
  })

  it('says what is wrong with a loan line, as the server would', () => {
    const loan = { ...emptyLine('m'), hasLoan: true, disbursedOn: '2026-06-01', amount: '10000', repaid: '0', rate: '2', instalments: '10' }
    expect(problem(loan, '2026-11-30')).toBeNull()
    expect(problem({ ...loan, disbursedOn: '2026-12-05' }, '2026-11-30')).toMatch(/baad/)
    expect(problem({ ...loan, repaid: '20000' }, '2026-11-30')).toMatch(/zyada/)
    expect(problem({ ...loan, rate: '12' }, '2026-11-30')).toMatch(/10%/)
    expect(problem({ ...loan, instalments: '0' }, '2026-11-30')).toMatch(/240/)
    expect(problem(emptyLine('m'), '2026-11-30')).toBeNull()
  })
})
