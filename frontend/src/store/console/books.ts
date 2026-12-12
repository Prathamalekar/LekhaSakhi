// Section 8.5, the books: "Hisaab jaanchiye", the journal, and corrections after the seal.
// Cash book, bank book, statements and year end come with their console screens (A7).
import { call } from '../../api/client'
import type { BooksCheck, Id, JournalRow, Proposal } from '../../api/types'

/** Re-check the chain, the seals and the signatures. */
export function check(): Promise<BooksCheck> {
  return call('get', '/books/check')
}

export function journal(limit = 50): Promise<JournalRow[]> {
  return call('get', '/ledger/entries', { query: { limit } })
}

/** A sealed entry is reversed only by a proposal that two office bearers sign. */
export function correction(entryId: Id, reason: string): Promise<Proposal> {
  return call('post', '/corrections', { body: { entry_id: entryId, reason } })
}
