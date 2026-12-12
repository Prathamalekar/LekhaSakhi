// Her income and cost diary (livelihoods): her own record, never the group's books. Only she can
// read it. An entry is read back by the server and counts only after her "haan".
import { call, download } from '../api/client'
import type { Activity, EntryAnswer, EntryDraft, Id, Income, Plan, PlanAnswer, PlanDraft } from '../api/types'

export function income(memberId: Id): Promise<Income> {
  return call('get', '/members/{member_id}/income', { path: { member_id: memberId } })
}

export function addActivity(memberId: Id, body: { kind: string; name?: string }): Promise<Activity> {
  return call('post', '/members/{member_id}/activities', { path: { member_id: memberId }, body })
}

export function logIncome(memberId: Id, body: { direction: 'in' | 'out'; amount: number; activity_id?: Id | null; note?: string }): Promise<EntryDraft> {
  return call('post', '/members/{member_id}/income', { path: { member_id: memberId }, body })
}

export function answerEntry(entryId: Id, said: { text?: string; decision?: 'yes' | 'no' }): Promise<EntryAnswer> {
  return call('post', '/livelihoods/entries/{entry_id}/answer', { path: { entry_id: entryId }, body: said })
}

// ---- Her plan to grow her income: steps drafted by the server, read back, kept after her "haan".

export function plans(memberId: Id): Promise<Plan[]> {
  return call('get', '/members/{member_id}/livelihood-plans', { path: { member_id: memberId } })
}

export function draftPlan(memberId: Id, body: { activity_id?: Id | null; kind?: string | null; wish: string; amount_needed?: number | null }): Promise<PlanDraft> {
  return call('post', '/members/{member_id}/livelihood-plans', { path: { member_id: memberId }, body })
}

export function answerPlan(planId: Id, said: { text?: string; decision?: 'yes' | 'no' }): Promise<PlanAnswer> {
  return call('post', '/livelihoods/plans/{plan_id}/answer', { path: { plan_id: planId }, body: said })
}

/** Her diary by month and activity, as Aajeevika's CSV (needs her consent to share with LokOS). */
export function aajeevikaCsv(memberId: Id, period: { start?: string; end?: string } = {}): Promise<Blob> {
  return download('/members/{member_id}/aajeevika.csv', { path: { member_id: memberId }, query: period })
}

export { keepFile } from './files'
