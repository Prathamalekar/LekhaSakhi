import { createContext } from 'react'

export type NavTarget = 'home' | 'members' | 'ledger' | 'settings'

/** The places this mode may go: the group phone has no console screens (app/ sets it). */
export const NavTargets = createContext<NavTarget[]>(['home', 'members', 'ledger', 'settings'])

/** On her own phone, the way back from the group's screens to her own account (app/ sets it). */
export const BackToMine = createContext<(() => void) | null>(null)
