// Registry of planned features shown as honest disabled "Jald" buttons (section 9).
// When a feature ships in the store and screen, remove it here and wire the real button.
// Already-wired features NOT listed here:
//   - "Phone par suniye" -> store/me.callMe (wired on Khata)
//   - Console "Reports" -> store/reports.minutesPdf & annualAccountsPdf (wired on Ledger)
//   - Settings "मराठी" -> store/language.languages() (existing ready/jald logic preserved)
//   - Group home: Abhyaas meeting, Raseed aur sandesh -> screens/meeting/Practice and MessagesLog
//   - Disputes: "Galat hai?" in Hisaab, Meri shikayatein, VO ko bhejiye; the VO's advice in Federation
//   - More: Sandesh, Seekhiye, Naya kya hai -> screens/me/Messages and Learn (store/help)
import {
  Building2,
  Download,
  FileSpreadsheet,
  FileUp,
  Flag,
  Forward,
  GraduationCap,
  IndianRupee,
  MessageSquare,
  PlayCircle,
  Scale,
  ScanLine,
  Send,
  Sparkles,
  type LucideIcon,
} from 'lucide-react'

export type FutureActionId =
  | 'upi_pay'
  | 'passbook_scan'
  | 'bank_reconcile'
  | 'statement_import'
  | 'cutoff_sheet'
  | 'lokos_export'
  | 'group_profile'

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

export const FUTURE_ACTIONS: Record<FutureActionId, FutureActionSpec> = {
  upi_pay: {
    id: 'upi_pay',
    label: 'UPI se bhariye',
    icon: IndianRupee,
    where: 'me_home_loan',
    note: 'Pay an instalment by UPI (store/me.payByUpi creates a link; screen & credit-match haan flow pending)',
  },
  passbook_scan: {
    id: 'passbook_scan',
    label: 'Passbook scan',
    icon: ScanLine,
    where: 'console_ledger',
    note: 'Photograph a bank passbook; each row is read back',
  },
  bank_reconcile: {
    id: 'bank_reconcile',
    label: 'Bank milan',
    icon: Scale,
    where: 'console_ledger',
    note: 'Bank reconciliation',
  },
  statement_import: {
    id: 'statement_import',
    label: 'Statement daaliye',
    icon: FileUp,
    where: 'console_ledger',
    note: 'Import a bank statement (CSV)',
  },
  cutoff_sheet: {
    id: 'cutoff_sheet',
    label: 'Cut-off sheet',
    icon: FileSpreadsheet,
    where: 'console_settings',
    note: 'Import a group existing books',
  },
  lokos_export: {
    id: 'lokos_export',
    label: 'LokOS file',
    icon: Download,
    where: 'console_ledger',
    note: 'Download LokOS workbooks',
  },
  group_profile: {
    id: 'group_profile',
    label: 'Samooh profile',
    icon: Building2,
    where: 'console_settings',
    note: 'Group profile, bylaws, bank accounts',
  },
}

export function futureActionsFor(where: FutureWhere): FutureActionSpec[] {
  return Object.values(FUTURE_ACTIONS).filter((a) => a.where === where)
}
