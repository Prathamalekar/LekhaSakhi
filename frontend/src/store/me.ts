// Section 8.4: her own space, on her own phone. Her balance is spoken only to her (rule 6).
// Goals, schemes, income and messages wait for the planner, livelihoods and notify modules.
import { call } from '../api/client'
import type { Balance, Consents, Id, LoanDetail, LoanRow, Overdue, Position, UpiLink } from '../api/types'

/** Savings by type, loan, dividend, interest and fines due. */
export function myPosition(memberId: Id): Promise<Position> {
  return call('get', '/ledger/positions/{member_id}', { path: { member_id: memberId } })
}

/** The line to speak for one number she taps. */
export function sayBalance(memberId: Id, kind: 'savings' | 'loan'): Promise<Balance> {
  return call('get', '/members/{member_id}/balance', { path: { member_id: memberId }, query: { kind } })
}

export interface MyLoan {
  loan: LoanDetail
  overdue: Overdue
}

/** Her loans: each one's schedule, instalments paid, and anything overdue. */
export async function myLoans(memberId: Id): Promise<MyLoan[]> {
  const rows: LoanRow[] = await call('get', '/loans', { query: { member_id: memberId } })
  return Promise.all(rows.map(async (row) => {
    const [loan, overdue] = await Promise.all([
      call('get', '/loans/{loan_id}', { path: { loan_id: row.id } }),
      call('get', '/loans/{loan_id}/overdue', { path: { loan_id: row.id } }),
    ])
    return { loan, overdue }
  }))
}

/** A UPI link for her payment; the phone draws the QR or opens a UPI app. */
export function payByUpi(memberId: Id, amount: number, purpose = ''): Promise<UpiLink> {
  return call('post', '/bank/upi-requests', { body: { member_id: memberId, amount, purpose } })
}

export function myConsents(memberId: Id): Promise<Consents> {
  return call('get', '/members/{member_id}/consents', { path: { member_id: memberId } })
}

/** She takes back one purpose; `said` is her spoken words. */
export function withdrawConsent(memberId: Id, purpose: string, said = ''): Promise<Consents> {
  return call('post', '/members/{member_id}/consents/{purpose}/withdraw', { path: { member_id: memberId, purpose }, body: { said } })
}
