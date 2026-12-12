// The group's own record in the console (registry, federation.linking): its profile and bylaws, its
// bank accounts, linking it to its VO with the VO's one-time code (read back, "haan"), and the
// cut-off sheet that brings in an existing group's balances (each row read back; nothing reaches the
// books until the CRP and two office bearers sign).
import { call } from '../../api/client'
import type { BankAccountIn, Bylaws, MemberProfile, ProfileConflict, Cutoff, FederationLink, GroupBankAccount, GroupProfile, Id, Proposal } from '../../api/types'

export function profile(groupId: Id): Promise<GroupProfile> {
  return call('get', '/groups/{group_id}', { path: { group_id: groupId } })
}

export function updateProfile(groupId: Id, body: { address?: string; formation_date?: string; reason: string }): Promise<GroupProfile> {
  return call('patch', '/groups/{group_id}', { path: { group_id: groupId }, body })
}

/** The rules in force today (the route needs the day: rules change by date). */
export function bylawsNow(groupId: Id, day = new Date().toISOString().slice(0, 10)): Promise<Bylaws> {
  return call('get', '/groups/{group_id}/bylaws/on', { path: { group_id: groupId }, query: { day } })
}

export function bankAccounts(groupId: Id): Promise<GroupBankAccount[]> {
  return call('get', '/groups/{group_id}/bank-accounts', { path: { group_id: groupId } })
}

export function addBankAccount(groupId: Id, body: BankAccountIn): Promise<GroupBankAccount> {
  return call('post', '/groups/{group_id}/bank-accounts', { path: { group_id: groupId }, body })
}

/** The VO a code names, read back. Nothing is linked yet. */
export function checkLink(groupId: Id, code: string): Promise<FederationLink> {
  return call('post', '/groups/{group_id}/federation-link/check', { path: { group_id: groupId }, body: { code } })
}

/** Her answer to the read-back: only "haan" links the group under its VO. */
export function link(groupId: Id, code: string, said: string): Promise<FederationLink> {
  return call('post', '/groups/{group_id}/federation-link', { path: { group_id: groupId }, body: { code, said } })
}

export function startCutoff(body: { cutoff_date: string; rows: Record<string, unknown>[]; earnings?: number }): Promise<Cutoff> {
  return call('post', '/cutoff-sheets', { body })
}

export function confirmCutoffRow(sheetId: Id, row: number, said: string): Promise<Cutoff> {
  return call('post', '/cutoff-sheets/{sheet_id}/rows/{row}/confirm', { path: { sheet_id: sheetId, row }, body: { said } })
}

export function submitCutoff(sheetId: Id): Promise<Proposal> {
  return call('post', '/cutoff-sheets/{sheet_id}/submit', { path: { sheet_id: sheetId } })
}

export function cancelCutoff(sheetId: Id): Promise<unknown> {
  return call('post', '/cutoff-sheets/{sheet_id}/cancel', { path: { sheet_id: sheetId } })
}

/** Two edits to the same field of a member's profile, waiting for a person to choose. */
export function conflicts(): Promise<ProfileConflict[]> {
  return call('get', '/profile-conflicts')
}

/** Keep the current value, or take the proposed one (saved as a new version, with history). */
export function resolveConflict(conflictId: Id, keep: 'current' | 'proposed'): Promise<MemberProfile> {
  return call('post', '/profile-conflicts/{conflict_id}/resolve', { path: { conflict_id: conflictId }, body: { keep } })
}
