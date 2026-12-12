// reports: her passbook (a spoken summary and a PDF), a meeting's minutes and the year-end accounts.
// The server makes each PDF when asked; nothing is kept but the one file the phone is showing.
import { call, download } from '../api/client'
import type { Id, PassbookSummary } from '../api/types'

export function passbook(memberId: Id): Promise<PassbookSummary> {
  return call('get', '/members/{member_id}/passbook', { path: { member_id: memberId } })
}

export function passbookPdf(memberId: Id): Promise<Blob> {
  return download('/members/{member_id}/passbook.pdf', { path: { member_id: memberId } })
}

export function minutesPdf(meetingId: Id): Promise<Blob> {
  return download('/meetings/{meeting_id}/minutes.pdf', { path: { meeting_id: meetingId } })
}

/** This financial year so far (1 April to today). */
export function annualAccountsPdf(): Promise<Blob> {
  return download('/reports/annual-accounts.pdf')
}

export { keepFile } from './files'
