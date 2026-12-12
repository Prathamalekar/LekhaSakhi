// Registry of planned features shown as honest disabled "Jald" buttons (section 9).
// When a feature ships in the store and screen, remove it here and wire the real button.
// Already-wired features NOT listed here:
//   - "Phone par suniye" -> store/me.callMe (wired on Khata)
//   - Console "Reports" -> store/reports.minutesPdf & annualAccountsPdf (wired on Ledger)
//   - Settings "मराठी" -> store/language.languages() (existing ready/jald logic preserved)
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
  | 'entry_dispute'
  | 'messages'
  | 'learn'
  | 'whats_new'
  | 'practice_meeting'
  | 'send_receipts'
  | 'passbook_scan'
  | 'bank_reconcile'
  | 'statement_import'
  | 'cutoff_sheet'
  | 'lokos_export'
  | 'group_profile'
  | 'vo_escalate'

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
  entry_dispute: {
    id: 'entry_dispute',
    label: 'Galat hai? Sudhaar maangiye',
    icon: Flag,
    where: 'me_entry_detail',
    note: 'Raise a dispute or correction settled in a meeting',
  },
  messages: {
    id: 'messages',
    label: 'Sandesh',
    icon: MessageSquare,
    where: 'me_more',
    note: 'Her WhatsApp receipts and reminders',
  },
  learn: {
    id: 'learn',
    label: 'Seekhiye',
    icon: GraduationCap,
    where: 'me_more',
    note: 'Short spoken lessons (interest, the seal, approvals)',
  },
  whats_new: {
    id: 'whats_new',
    label: 'Naya kya hai',
    icon: Sparkles,
    where: 'me_more',
    note: 'What changed in this update, spoken once',
  },
  practice_meeting: {
    id: 'practice_meeting',
    label: 'Abhyaas meeting',
    icon: PlayCircle,
    where: 'group_home',
    note: 'A practice meeting that saves nothing',
  },
  send_receipts: {
    id: 'send_receipts',
    label: 'Receipt bhejiye',
    icon: Send,
    where: 'group_home',
    note: 'Send members receipts after a meeting',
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
  vo_escalate: {
    id: 'vo_escalate',
    label: 'VO ko bhejiye',
    icon: Forward,
    where: 'federation',
    note: 'Escalate a dispute to the VO',
  },
}

export function futureActionsFor(where: FutureWhere): FutureActionSpec[] {
  return Object.values(FUTURE_ACTIONS).filter((a) => a.where === where)
}
