// Pure helpers for the meeting's extra screens (Agenda, Group money) and phone codes. No I/O.
import type { Agenda } from '../store/types'
import type { GroupMoneyKind } from '../voice/readback'

/** "12345678" as "1234 5678", easier to read aloud. */
export function spaced(code: string): string {
  return code.length === 8 ? `${code.slice(0, 4)} ${code.slice(4)}` : code
}

/** Today's dues added up (each member's own total, as the server counts it). */
export function duesTotal(items: Agenda['items']): number {
  return items.reduce((sum, i) => sum + (i.kind === 'dues' && i.dues ? i.dues.total : 0), 0)
}

export const NEEDS_PURPOSE: readonly GroupMoneyKind[] = ['grant', 'other_receipt', 'expense']
export const INSTITUTIONS = ['VO', 'CLF', 'SRLM', 'Bank', 'Others'] as const
export const isWhole = (v: string) => /^\d+$/.test(v.trim()) && Number(v) > 0

/** The group money form as the server takes it, or null while something is missing. */
export function groupMoneyBody(kind: GroupMoneyKind, amount: string, purpose: string, institution: string, interest: string) {
  if (!isWhole(amount)) return null
  if (NEEDS_PURPOSE.includes(kind) && !purpose.trim()) return null
  if (kind === 'vo_repayment' && (!institution || !(interest.trim() === '' || /^\d+$/.test(interest.trim())))) return null
  return {
    kind, amount: Number(amount), interest: kind === 'vo_repayment' ? Number(interest || 0) : 0,
    mode: 'cash' as const, institution: (kind === 'vo_repayment' ? institution : '') as '' | (typeof INSTITUTIONS)[number],
    reference: '', purpose: NEEDS_PURPOSE.includes(kind) ? purpose.trim() : '',
  }
}
