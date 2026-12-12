// Registry of planned features shown as honest disabled "Jald" buttons (section 9).
// When a feature ships in the store and screen, remove it here and wire the real button.
// Already-wired features NOT listed here:
//   - "Phone par suniye" -> store/me.callMe (wired on Khata)
//   - Console "Reports" -> store/reports.minutesPdf & annualAccountsPdf (wired on Ledger)
//   - Settings "मराठी" -> store/language.languages() (existing ready/jald logic preserved)
//   - Group home: Abhyaas meeting, Raseed aur sandesh -> screens/meeting/Practice and MessagesLog
//   - Settings: Samooh profile (bank khaate, niyam, VO se jodiye), Cut-off sheet -> screens/console/GroupProfile, Cutoff
//   - Ledger: passbook scan, statement, bank milan, LokOS files -> screens/console/BankTools
//   - Disputes: "Galat hai?" in Hisaab, Meri shikayatein, VO ko bhejiye; the VO's advice in Federation
//   - More: Sandesh, Seekhiye, Naya kya hai -> screens/me/Messages and Learn (store/help)
//   - Khata and Loan: UPI se bhariye -> screens/me/PayUpi (her "haan" to the matched credit)
import type { LucideIcon } from 'lucide-react'

// Nothing is waiting now: every feature that was listed here is wired. A new planned feature is added
// to FutureActionId and FUTURE_ACTIONS, shown with components/FutureAction, and removed when it ships.
export type FutureActionId = string

export type FutureWhere =
  | 'me_home_loan'
  | 'me_entry_detail'
  | 'me_more'
  | 'group_home'
  | 'console_ledger'
  | 'console_settings'
  | 'federation'

export interface FutureActionSpec {
  id: FutureActionId
  label: string
  icon: LucideIcon
  where: FutureWhere
  note: string
}

export const FUTURE_ACTIONS: Partial<Record<FutureActionId, FutureActionSpec>> = {}

export function futureActionsFor(where: FutureWhere): FutureActionSpec[] {
  return Object.values(FUTURE_ACTIONS).filter((a): a is FutureActionSpec => a !== undefined && a.where === where)
}
