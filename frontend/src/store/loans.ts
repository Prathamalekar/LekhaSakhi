// Section 8.2, loans in the meeting (docs/PRODUCT_SPEC.md, "A loan from request to closure"):
// her request, read back until she says "haan"; the rules' appraisal, each reason spoken; the
// group's decision with the tally of hands; then the disbursement goes to the office bearers as a
// proposal. Nothing here moves money. Online for now: these need the server's rules and books.
import { call } from '../api/client'
import type { Appraisal, DecisionIn, DisbursementIn, Id, LoanRequest, LoanRequestIn, LoanRequestLine, Proposal } from '../api/types'

/** The requests not yet decided (or with `status`, only those). */
export function requests(status?: string): Promise<LoanRequest[]> {
  return call('get', '/loans/requests', { query: status ? { status } : {} })
}

/** Her request as a draft, with the line to read back to her. Nothing counts before "haan". */
export function newRequest(body: LoanRequestIn): Promise<LoanRequestLine> {
  return call('post', '/loans/requests', { body })
}

/** Her answer to the read-back: "haan" sends it to the group, "nahi" cancels it. */
export function answer(requestId: Id, said: string): Promise<LoanRequest> {
  return call('post', '/loans/requests/{request_id}/answer', { path: { request_id: requestId }, body: { said } })
}

/** What the rules say, each check with its spoken reason. The group decides, not the rules. */
export function appraise(requestId: Id): Promise<Appraisal> {
  return call('post', '/loans/requests/{request_id}/appraise', { path: { request_id: requestId } })
}

/** The group's yes or no, with the hands counted, read back to the group. */
export function decide(requestId: Id, body: DecisionIn): Promise<LoanRequestLine> {
  return call('post', '/loans/requests/{request_id}/decision', { path: { request_id: requestId }, body })
}

/** An approved loan goes to the office bearers to sign; it never posts by itself. */
export function proposeDisbursement(requestId: Id, body: DisbursementIn): Promise<Proposal> {
  return call('post', '/loans/requests/{request_id}/disbursement', { path: { request_id: requestId }, body })
}
