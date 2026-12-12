// A practice meeting (meetings.practice): training on a copy of the group's balances. Turns use the
// real meeting's rules (read back, "haan"), but nothing posts to the books, and every line it says
// starts with "अभ्यास" so nobody mistakes it for the real thing.
import { call } from '../api/client'
import type { Id, Practice } from '../api/types'

export function start(): Promise<Practice> {
  return call('post', '/practice-meetings')
}

export function turn(practiceId: Id, body: { member_id: Id; savings: number; repayment: number; fine: number }): Promise<Practice> {
  return call('post', '/practice-meetings/{practice_id}/turns', { path: { practice_id: practiceId }, body })
}

export function confirm(practiceId: Id, said: string): Promise<Practice> {
  return call('post', '/practice-meetings/{practice_id}/confirm', { path: { practice_id: practiceId }, body: { said } })
}

export function end(practiceId: Id): Promise<Practice> {
  return call('post', '/practice-meetings/{practice_id}/end', { path: { practice_id: practiceId } })
}
