// Approvals as data: who has signed a proposal, who still can, and what comes next. The server
// decides everything (it checks every signature); this only shapes it for the screen and the voice.
import type { Meeting, Proposal, ProposalKind, SignerRole } from '../store/types'

/** Each kind's title. The server sends the kind as text, so an unknown one has no title. */
export const KIND_TITLE: Record<ProposalKind, string> & Record<string, string | undefined> = {
  meeting_open: 'Baithak kholna', meeting_seal: 'Baithak ki muhar', loan: 'Loan', withdrawal: 'Bachat nikaalna',
  deposit: 'Jama', correction: 'Galti ka sudhaar', office_bearers: 'Padadhikari badalna',
  pause_money: 'Paisa rokna', resume_money: 'Paisa phir chalu karna', revoke_device: 'Phone hataana',
  recovery: 'Khoya phone badalna', group_payment: 'Samooh ka paisa',
}

export const ROLE_LABEL: Record<SignerRole, string> & Record<string, string | undefined> = {
  president: 'Adhyaksh', secretary: 'Sachiv', treasurer: 'Koshadhyaksh', crp: 'CRP',
}

/** Why she cannot sign, in a few words for the ring under her name. */
export const WHY_NOT: Record<string, string> = {
  no_passkey: 'Phone nahi juda',
  own_request: 'Apna prastaav',
  signed_already: 'Ho gaya',
  not_present: 'Baithak mein nahi',
  not_waiting: 'Faisla ho chuka',
  not_office_bearer: 'Padadhikari nahi',
}

export type RingState = 'signed' | 'refused' | 'ready' | 'blocked'

export interface Ring {
  personId: string
  name: string
  nameHi: string             // her name in Devanagari, for what Sakhi says
  role: SignerRole | string
  state: RingState
  note: string | null
}

/** One ring per office bearer: signed (green), refused (red), ready to sign, or blocked with the reason. */
export function rings(p: Proposal): Ring[] {
  const signed = new Map(p.signed.map((s) => [s.person_id, s]))
  return p.signers.map((s) => {
    const done = signed.get(s.person_id)
    const nameHi = s.name_devanagari || s.name
    if (done) return { personId: s.person_id, name: s.name, nameHi, role: s.role, state: done.decision === 'approve' ? 'signed' : 'refused', note: done.reason || null }
    if (s.can_sign && p.status === 'waiting') return { personId: s.person_id, name: s.name, nameHi, role: s.role, state: 'ready', note: null }
    return { personId: s.person_id, name: s.name, nameHi, role: s.role, state: 'blocked', note: WHY_NOT[s.why_not ?? ''] ?? s.why_not }
  })
}

/** How many more yeses it needs. */
export function left(p: Proposal): number {
  return p.status === 'waiting' || p.status === 'draft' ? Math.max(p.required_count - p.approvals, 0) : 0
}

/**
 * signing - still collecting fingerprints
 * held    - approved, but waiting to run (for example while the group's money is paused)
 * done    - it ran
 * stopped - refused, expired, withdrawn, or it failed (the reason is in status_line)
 */
export type Phase = 'signing' | 'held' | 'done' | 'stopped'

export function phaseOf(p: Proposal): Phase {
  if (p.status === 'waiting' || p.status === 'draft') return 'signing'
  if (p.status === 'approved') return 'held'
  if (p.status === 'executed') return 'done'
  return 'stopped'
}

/** Only two office bearers came: two yeses are enough to open with a spoken reason. */
export const TWO_WITH_REASON = 2

export function canOpenWithTwo(p: Proposal | null): boolean {
  return Boolean(p && p.kind === 'meeting_open' && p.status === 'waiting' && p.approvals >= TWO_WITH_REASON)
}

/**
 * Where a meeting is, for choosing the screen:
 * quorum   - waiting for the opening fingerprints
 * turns    - open: attendance and each member's turn
 * seal     - cash counted and closed: the seal is next
 * sealed   - done
 */
export type MeetingStage = 'quorum' | 'turns' | 'seal' | 'sealed'

export function stageOf(m: Pick<Meeting, 'status'>): MeetingStage {
  if (m.status === 'opening') return 'quorum'
  if (m.status === 'open') return 'turns'
  if (m.status === 'closed') return 'seal'
  return 'sealed'
}
