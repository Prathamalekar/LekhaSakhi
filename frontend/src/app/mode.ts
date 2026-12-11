// The mode switch (docs/ANDROID_APP.md section 5.3), as data: where the app starts, from what it
// knows about this phone. No I/O here, so every branch is tested.
import type { NavTarget } from '../components/navTargets'
import type { Me } from '../store/types'

/**
 * enrol    - a phone not yet bound: it needs an enrolment code (S4, screens/shared/Enrol)
 * sign_in  - bound, but signing in failed and nothing was kept from before
 * meeting  - the group phone: the meeting screens
 * me       - her own phone: her space, and approvals for office bearers
 * console  - a browser: the bookkeeper's and the CRP's screens, and the meeting
 */
export type Mode = 'enrol' | 'sign_in' | 'meeting' | 'me' | 'console'

export interface Known {
  native: boolean        // running inside the Android app (Capacitor), not a browser
  bound: boolean         // this phone has redeemed an enrolment code
  me: Me | null          // who is signed in, from GET /me or its kept copy
}

export function modeFor({ native, bound, me }: Known): Mode {
  if (native && !bound) return 'enrol'
  if (!me) return native ? 'sign_in' : 'console'
  if (me.device?.kind === 'group_phone') return 'meeting'
  if (me.device?.kind === 'personal') return 'me'
  return native ? 'sign_in' : 'console'
}

/** The roles that may manage the group's people (the server's manage_people rule). */
const MANAGERS = new Set(['crp', 'bookkeeper', 'president', 'secretary', 'treasurer'])

/**
 * Whether her own phone also offers the group's screens ("Samooh sambhaliye"): members, office
 * bearers, phone codes and the meeting, online. The server still checks every call.
 */
export function managesGroup(me: Me | null): boolean {
  return Boolean(me?.roles.some((r) => MANAGERS.has(r)))
}

/** The places each mode may go. The group phone has no console screens. */
export function navFor(mode: 'meeting' | 'console'): NavTarget[] {
  return mode === 'console' ? ['home', 'members', 'ledger', 'settings'] : ['home', 'settings']
}

/** Inside the Android app, Capacitor puts itself on window. */
export function isNative(): boolean {
  const cap = (globalThis as { Capacitor?: { isNativePlatform?: () => boolean } }).Capacitor
  return Boolean(cap?.isNativePlatform?.())
}
