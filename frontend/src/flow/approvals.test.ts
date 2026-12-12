import { describe, expect, it } from 'vitest'
import type { Proposal } from '../store/types'
import { canOpenWithTwo, left, phaseOf, rings, stageOf } from './approvals'

const proposal = (o: Partial<Proposal> = {}): Proposal => ({
  id: 'P1', kind: 'meeting_open', status: 'waiting', meeting_id: 'M1', for_member_id: null, payload: {}, payload_hash: 'h',
  required_count: 3, approvals: 0, signed: [], reason: '', result: {}, expires_at: '',
  read_back: { speak: '', show: '' }, status_line: { speak: '', show: '' },
  signers: [
    { person_id: 'S', name: 'Sunita', role: 'president', member_id: 'm1', can_sign: true, why_not: null },
    { person_id: 'K', name: 'Kamla', role: 'secretary', member_id: 'm2', can_sign: true, why_not: null },
    { person_id: 'R', name: 'Rekha', role: 'treasurer', member_id: 'm3', can_sign: false, why_not: 'no_passkey' },
  ],
  ...o,
})

describe('rings', () => {
  it('shows each office bearer as ready, signed, refused or blocked with the reason', () => {
    const p = proposal({
      approvals: 1,
      signed: [{ person_id: 'S', name: 'Sunita', role: 'president', decision: 'approve', reason: '', signed_at: '' }],
      signers: proposal().signers.map((s) => (s.person_id === 'S' ? { ...s, can_sign: false, why_not: 'signed_already' } : s)),
    })
    expect(rings(p).map((r) => [r.name, r.state, r.note])).toEqual([
      ['Sunita', 'signed', null], ['Kamla', 'ready', null], ['Rekha', 'blocked', 'Phone nahi juda']])
  })
  it('keeps a refusal and its reason', () => {
    const p = proposal({ status: 'rejected', signed: [{ person_id: 'K', name: 'Kamla', role: 'secretary', decision: 'reject', reason: 'rakam zyada', signed_at: '' }] })
    expect(rings(p)[1]).toMatchObject({ state: 'refused', note: 'rakam zyada' })
    expect(rings(p)[0].state).toBe('blocked')             // nobody signs a decided proposal
  })
})

describe('what comes next', () => {
  it('counts the yeses still needed', () => {
    expect(left(proposal({ approvals: 1 }))).toBe(2)
    expect(left(proposal({ approvals: 3, status: 'executed' }))).toBe(0)
  })
  it('maps every status to a phase', () => {
    expect(['draft', 'waiting', 'approved', 'executed', 'rejected', 'expired', 'cancelled', 'failed']
      .map((status) => phaseOf(proposal({ status: status as Proposal['status'] }))))
      .toEqual(['signing', 'signing', 'held', 'done', 'stopped', 'stopped', 'stopped', 'stopped'])
  })
  it('offers opening with a reason only after two yeses on a waiting opening', () => {
    expect(canOpenWithTwo(proposal({ approvals: 1 }))).toBe(false)
    expect(canOpenWithTwo(proposal({ approvals: 2 }))).toBe(true)
    expect(canOpenWithTwo(proposal({ approvals: 2, kind: 'loan' }))).toBe(false)
    expect(canOpenWithTwo(proposal({ approvals: 2, status: 'cancelled' }))).toBe(false)
    expect(canOpenWithTwo(null)).toBe(false)
  })
  it('chooses the meeting screen from its status', () => {
    expect((['opening', 'open', 'closed', 'sealed'] as const).map((status) => stageOf({ status })))
      .toEqual(['quorum', 'turns', 'seal', 'sealed'])
  })
})
