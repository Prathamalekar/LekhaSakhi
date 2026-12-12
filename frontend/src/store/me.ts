// Section 8.4: her own space, on her own phone. Her balance is spoken only to her (rule 6).
// Goals, schemes and income wait for the planner and livelihoods modules.
import { call } from '../api/client'
import { ApiError } from '../api/errors'
import { qrMatrix } from '../native/qr'
import type { Balance, BalanceCall, Consents, Id, LoanDetail, LoanRequest, LoanRequestLine, LoanRow, Overdue, Position, UpiLink, UpiRequest } from '../api/types'

/** An answer, or with no network the last one this phone had ("as of last sync"). */
export interface Kept<T> {
  value: T
  stale: boolean
}

// Kept in memory only: a balance is not written to the phone's storage (rule 6).
const kept = new Map<string, unknown>()

async function orKept<T>(key: string, run: () => Promise<T>): Promise<Kept<T>> {
  try {
    const value = await run()
    kept.set(key, value)
    return { value, stale: false }
  } catch (err) {
    if (err instanceof ApiError && err.status === 0 && kept.has(key)) return { value: kept.get(key) as T, stale: true }
    throw err
  }
}


/** Savings by type, loan, dividend, interest and fines due. */
export function myPosition(memberId: Id): Promise<Position> {
  return call('get', '/ledger/positions/{member_id}', { path: { member_id: memberId } })
}

/** Her khata, or the last one this phone had. */
export function khata(memberId: Id): Promise<Kept<Position>> {
  return orKept(`position:${memberId}`, () => myPosition(memberId))
}

/** The line to speak for one number she taps. */
export function sayBalance(memberId: Id, kind: 'savings' | 'loan'): Promise<Balance> {
  return call('get', '/members/{member_id}/balance', { path: { member_id: memberId }, query: { kind } })
}

/** Her phone rings and a Hindi voice reads out her savings and loan (notify, through Twilio). */
export function callMe(memberId: Id): Promise<BalanceCall> {
  return call('post', '/members/{member_id}/balance-call', { path: { member_id: memberId } })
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

/** Her loans, or the last ones this phone had. */
export function loans(memberId: Id): Promise<Kept<MyLoan[]>> {
  return orKept(`loans:${memberId}`, () => myLoans(memberId))
}

/** A UPI link for her payment; the phone draws the QR or opens a UPI app. */
export function payByUpi(memberId: Id, amount: number, purpose: 'savings' | 'repayment' = 'savings'): Promise<UpiLink> {
  return call('post', '/bank/upi-requests', { body: { member_id: memberId, amount, purpose } })
}

/** Her UPI payments: open, credited and waiting for her "haan" (with the read-back), or paid. */
export function myUpiPayments(memberId: Id): Promise<UpiRequest[]> {
  return call('get', '/bank/upi-requests', { query: { member_id: memberId } })
}

/** Her "haan" to a credited payment posts it; "nahi" puts it back. */
export function answerUpi(requestId: Id, said: string): Promise<UpiRequest> {
  return call('post', '/bank/upi-requests/{request_id}/answer', { path: { request_id: requestId }, body: { said } })
}

/** The payment link as a QR, for paying from another phone: the dark squares, row by row. */
export const upiQr = (link: string): boolean[][] => qrMatrix(link)

export function myConsents(memberId: Id): Promise<Consents> {
  return call('get', '/members/{member_id}/consents', { path: { member_id: memberId } })
}

/** She takes back one purpose; `said` is her spoken words. */
export function withdrawConsent(memberId: Id, purpose: string, said = ''): Promise<Consents> {
  return call('post', '/members/{member_id}/consents/{purpose}/withdraw', { path: { member_id: memberId, purpose }, body: { said } })
}

/** Her own loan request from her phone: saved as a draft, with the line to read back to her. */
export function askForLoan(memberId: Id, body: { amount: number; period_months: number; purpose: string; utterance?: string }): Promise<LoanRequestLine> {
  return call('post', '/members/{member_id}/loan-requests', { path: { member_id: memberId }, body })
}

/** Her answer to the read-back: "haan" sends it to the group for its meeting, "nahi" drops it. */
export function answerLoan(requestId: Id, said: string): Promise<LoanRequest> {
  return call('post', '/loans/requests/{request_id}/answer', { path: { request_id: requestId }, body: { said } })
}
