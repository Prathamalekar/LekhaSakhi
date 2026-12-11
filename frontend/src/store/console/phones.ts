// Section 8.5, phones: the 8-digit codes that bind a phone (S4). A people manager (the CRP, the
// bookkeeper or an office bearer) makes one on her own phone or in the console and reads it to
// the person, who types it into the new phone within 15 minutes. The code is shown once.
import { call } from '../../api/client'
import type { Enrolment, Id, RoleRow } from '../../api/types'

/** Everyone with a role in the group today, with the member each one is. */
export function roles(): Promise<RoleRow[]> {
  return call('get', '/roles')
}

/** A code for one person's phone: her own (`personal`) or the group's shared phone. */
export function makeCode(personId: Id, kind: 'personal' | 'group_phone'): Promise<Enrolment> {
  return call('post', '/enrolments', { body: { person_id: personId, kind } })
}

/** The person a member already is (an office bearer, or a member given a phone before), if any. */
export function personOf(memberId: Id, rows: RoleRow[]): Id | null {
  return rows.find((r) => r.member_id === memberId && !r.ended_at)?.person_id ?? null
}

/**
 * A code for a member's own phone. A member who signs in needs to be a person with the "member"
 * role first; that is made once, the first time, and reused after.
 */
export async function codeForMember(memberId: Id, name: string): Promise<Enrolment> {
  let personId = personOf(memberId, await roles())
  if (!personId) {
    personId = (await call('post', '/people', { body: { name } })).id
    await call('post', '/people/{person_id}/roles', {
      path: { person_id: personId },
      body: { role: 'member', member_id: memberId, resolution: 'her own phone' },
    })
  }
  return makeCode(personId, 'personal')
}
