// A VO's or CLF's view of the groups under it (totals only), its seal inbox, and the community
// investment fund (CIF): the SHG asks, the VO's office bearers sign the loan on their own phones,
// and a repayment counts after the VO's "haan" to its read-back.
import { call } from '../api/client'
import type { Advice, EscalatedDispute, LinkCode, CifList, CifLoan, CifPayment, FederationDashboard, Id, MeFederation, SealInbox } from '../api/types'

export type { CifLoan, FederationDashboard, MeFederation }

export function dashboard(groupId: Id): Promise<FederationDashboard> {
  return call('get', '/federation/{group_id}/dashboard', { path: { group_id: groupId } })
}

export function seals(groupId: Id): Promise<SealInbox> {
  return call('get', '/federation/{group_id}/seals', { path: { group_id: groupId } })
}

export function cifLoans(groupId: Id): Promise<CifList> {
  return call('get', '/federation/{group_id}/cif', { path: { group_id: groupId } })
}

/** A proposal for the VO's office bearers; the money leaves the VO's bank when they have signed. */
export function approveCif(cifId: Id, ratePercentPerYear: number): Promise<CifLoan> {
  return call('post', '/federation/cif/{cif_id}/approve', {
    path: { cif_id: cifId }, body: { rate_bp_per_year: Math.round(ratePercentPerYear * 100) },
  })
}

export function declineCif(cifId: Id, reason: string): Promise<CifLoan> {
  return call('post', '/federation/cif/{cif_id}/decline', { path: { cif_id: cifId }, body: { reason } })
}

export function collectCif(cifId: Id, principal: number, interest: number): Promise<CifPayment> {
  return call('post', '/federation/cif/{cif_id}/payments', { path: { cif_id: cifId }, body: { principal, interest } })
}

export function answerCifPayment(paymentId: Id, said: string): Promise<CifPayment> {
  return call('post', '/federation/cif-payments/{payment_id}/answer', { path: { payment_id: paymentId }, body: { said } })
}

/** The SHG's side: ask its VO, and hear where each request stands. */
export function askCif(groupId: Id, amount: number, periodMonths: number, purpose: string): Promise<CifLoan> {
  return call('post', '/groups/{group_id}/cif', { path: { group_id: groupId }, body: { amount, period_months: periodMonths, purpose } })
}

export function shgCif(groupId: Id): Promise<CifList> {
  return call('get', '/groups/{group_id}/cif', { path: { group_id: groupId } })
}

/** Disputes members of the groups under this VO chose to send it (her words, never her balance). */
export function escalatedDisputes(voId: Id): Promise<EscalatedDispute[]> {
  return call('get', '/federation/{group_id}/disputes', { path: { group_id: voId } })
}

/** The VO's advice, in its words; the SHG still settles the dispute in its own meeting. */
export function advise(voId: Id, disputeId: Id, said: string): Promise<Advice> {
  return call('post', '/federation/{group_id}/disputes/{dispute_id}/advice', { path: { group_id: voId, dispute_id: disputeId }, body: { said } })
}

/** A one-time code (48 hours) the VO's people tell an SHG, so the SHG links itself from the app. */
export function makeLinkCode(voId: Id): Promise<LinkCode> {
  return call('post', '/federation/{group_id}/link-codes', { path: { group_id: voId } })
}
