// The group's bank in the console (bank, integrations/lokos): a passbook photo read row by row (each
// read back, kept after "haan"), the bank's CSV statement, the reconciliation for a period, and the
// LokOS workbooks. Money moves only by the bank module's own rules; these only record and compare.
import { call, download, upload } from '../../api/client'
import type { BankAccount, BankRow, Id, Reconciliation, Scanned, StatementImport } from '../../api/types'

export function accounts(): Promise<BankAccount[]> {
  return call('get', '/bank/accounts')
}

export function passbookPhoto(accountId: Id, photo: File): Promise<Scanned> {
  const form = new FormData()
  form.append('photo', photo, photo.name || 'passbook.jpg')
  return upload('/bank/accounts/{account_id}/passbook', { path: { account_id: accountId } }, form)
}

/** Her answer to one passbook row's read-back; `direction` when the photo did not show in or out. */
export function answerRow(rowId: Id, said: string, direction?: 'in' | 'out'): Promise<BankRow> {
  return call('post', '/bank/rows/{row_id}/answer', { path: { row_id: rowId }, body: { said, direction: direction ?? null } })
}

export function waitingRows(accountId: Id): Promise<BankRow[]> {
  return call('get', '/bank/accounts/{account_id}/rows', { path: { account_id: accountId }, query: { status: 'candidate' } })
}

export function importStatement(accountId: Id, file: File): Promise<StatementImport> {
  const form = new FormData()
  form.append('file', file, file.name || 'statement.csv')
  return upload('/bank/accounts/{account_id}/statement', { path: { account_id: accountId } }, form)
}

export function reconcile(accountId: Id, start: string, end: string): Promise<Reconciliation> {
  return call('post', '/bank/accounts/{account_id}/reconcile', { path: { account_id: accountId }, body: { start, end } })
}

export function lokosCutoff(): Promise<Blob> {
  return download('/lokos/cutoff.xlsx')
}

export function lokosProfiles(): Promise<Blob> {
  return download('/lokos/profiles.xlsx')
}

export function lokosMeeting(meetingId: Id): Promise<Blob> {
  return download('/lokos/meetings/{meeting_id}.xlsx', { path: { meeting_id: meetingId } })
}
