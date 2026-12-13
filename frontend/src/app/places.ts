// The places Sakhi can open, by app: her own phone's screens, and the group's.
import type { Place } from '../flow/route'
import { canScanQr } from '../store/offlineApproval'
import type { Me } from '../store/types'

/** The places her phone opens itself (the group's screens are the App's to switch to). */
export const ME_PLACES: readonly Place[] = ['khata', 'loan', 'loan_request', 'goals', 'schemes', 'income', 'approvals',
  'scan', 'privacy', 'settings', 'call', 'passbook', 'federation', 'help']

/** The meeting's steps Sakhi does from one sentence (she still hears it read back and says "haan"). */
export const MEETING_STEPS: readonly Place[] = ['attendance', 'meeting_loan', 'group_money', 'turn']

/** The group's screens Sakhi can open ("sadasya kholo"); settings is the group phone's own there. */
export const GROUP_PLACES: readonly Place[] = ['group', 'members', 'ledger', 'meeting', 'settings', ...MEETING_STEPS]

/** What Sakhi may open for her on her own phone. */
export function mePlaces(me: Me, manages: boolean): Place[] {
  const own: Place[] = me.member_id ? ['loan_request', 'goals', 'schemes', 'income', 'call', 'passbook'] : []
  return [...(me.member_id ? ['khata', 'loan'] as const : []), ...own, 'approvals', 'privacy', 'settings', 'help', ...(canScanQr() ? ['scan' as const] : []),
    ...(manages ? ['group', 'members', 'ledger', 'meeting', ...MEETING_STEPS] as const : []),
    ...(me.federations?.length ? ['federation' as const] : [])]
}
