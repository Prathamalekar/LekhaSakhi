// Navigation context for Her Phone's 4 primary bottom-bar tabs (Home, Hisaab, Reports, More).
import { createContext, useContext } from 'react'

export type MeTab = 'khata' | 'hisaab' | 'reports' | 'more'

export interface MeNavState {
  active: MeTab
  onTab: (tab: MeTab) => void
  pendingApprovals?: number
}

export const MeNavContext = createContext<MeNavState | null>(null)

export function useMeNav(): MeNavState | null {
  return useContext(MeNavContext)
}
