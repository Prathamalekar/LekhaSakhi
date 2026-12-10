// Section 8.5, members and the group: the CRP's and the bookkeeper's screens, in a browser.
// Profiles, bylaws, people, phones, cut-off sheets and bank accounts come with their console
// screens (A7); their routes are in the contract already.
import { call } from '../../api/client'
import type { Group, GroupIn, Id, Member, MemberIn } from '../../api/types'

/** Create the group, or change its settings. */
export function saveGroup(body: GroupIn): Promise<Group> {
  return call('post', '/group', { body })
}

/** A new member, saved only with her consent as heard. */
export function addMember(body: MemberIn): Promise<Member> {
  return call('post', '/members', { body })
}

export function removeMember(id: Id): Promise<unknown> {
  return call('delete', '/members/{member_id}', { path: { member_id: id } })
}

/** Development only: wipe everything, and load the demo group if asked. */
export function reset(withDemo: boolean): Promise<Group | null> {
  return call('post', '/demo/reset', { body: { with_demo: withDemo } })
}
