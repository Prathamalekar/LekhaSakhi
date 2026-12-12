// Her disputes (trust): she says what is wrong with her record, in her words; the group settles it in
// an open meeting (a correction proposal or an explanation, read aloud). If she is not satisfied with
// an explanation she may send it to her VO, whose advice comes back to her.
import { call } from '../api/client'
import type { Dispute, DisputeAnswer, Id } from '../api/types'

export function open(memberId: Id, said: string): Promise<DisputeAnswer> {
  return call('post', '/members/{member_id}/disputes', { path: { member_id: memberId }, body: { said } })
}

export function mine(memberId: Id): Promise<Dispute[]> {
  return call('get', '/disputes', { query: { member_id: memberId } })
}

export function toVo(disputeId: Id, said: string): Promise<DisputeAnswer> {
  return call('post', '/disputes/{dispute_id}/escalate', { path: { dispute_id: disputeId }, body: { said } })
}
