// Her goals and the schemes she may join (planner), and the group's readiness for a bank loan.
// A goal is drafted, read back by the server, and kept only after her "haan".
import { call } from '../api/client'
import type { Goal, GoalAnswer, GoalDraft, Goals, Id, MySchemes, Readiness, Referral } from '../api/types'

export type { Goal }

export function goals(memberId: Id): Promise<Goals> {
  return call('get', '/members/{member_id}/goals', { path: { member_id: memberId } })
}

export function draftGoal(memberId: Id, body: { kind: string; amount: number; target_date: string; title?: string; utterance?: string }): Promise<GoalDraft> {
  return call('post', '/members/{member_id}/goals', { path: { member_id: memberId }, body })
}

export function answerGoal(goalId: Id, said: { text?: string; decision?: 'yes' | 'no' }): Promise<GoalAnswer> {
  return call('post', '/planner/goals/{goal_id}/answer', { path: { goal_id: goalId }, body: said })
}

export function closeGoal(goalId: Id, reached: boolean): Promise<GoalAnswer> {
  return call('post', '/planner/goals/{goal_id}/close', { path: { goal_id: goalId }, body: { reached } })
}

export function mySchemes(memberId: Id, daughterUnder10: boolean | null): Promise<MySchemes> {
  const query = daughterUnder10 === null ? {} : { daughter_under_10: daughterUnder10 }
  return call('get', '/members/{member_id}/schemes', { path: { member_id: memberId }, query })
}

export function recordEnrolment(memberId: Id, schemeId: string, status: 'interested' | 'applied' | 'active' | 'stopped') {
  return call('post', '/members/{member_id}/schemes/{scheme_id}', { path: { member_id: memberId, scheme_id: schemeId }, body: { status } })
}

export function readiness(want: number | null): Promise<Readiness> {
  return call('get', '/planner/readiness', { query: want ? { want } : {} })
}

/** `refer`: where to go, what to take and what to say there, said aloud; and the scheme's official page. */
export function referral(schemeId: string): Promise<Referral> {
  return call('get', '/schemes/{scheme_id}/referral', { path: { scheme_id: schemeId } })
}
