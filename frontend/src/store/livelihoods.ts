// Her income and cost diary (livelihoods): her own record, never the group's books. Only she can
// read it. An entry is read back by the server and counts only after her "haan".
import { call } from '../api/client'
import type { Activity, EntryAnswer, EntryDraft, Id, Income } from '../api/types'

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
