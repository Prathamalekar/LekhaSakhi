import type { Member, MemberStatus } from '../api/types'
import { rupees } from './ui'

const LOOK: Record<MemberStatus, { box: string; label: string }> = {
  waiting: { box: 'bg-white border-stone-300', label: 'Baaki' },
  pending: { box: 'bg-sky-50 border-sky-400', label: 'Adhoora' },
  confirmed: { box: 'bg-emerald-100 border-emerald-500', label: 'Ho gaya ✓' },
  recheck: { box: 'bg-amber-100 border-amber-500', label: 'Dobara dekhein' },
  absent: { box: 'bg-stone-100 border-stone-200 opacity-60', label: 'Nahi aayi' },
}

export function MemberTile({ member, status, onClick, showBalances = true }: {
  member: Member
  status: MemberStatus
  onClick?: () => void
  showBalances?: boolean
}) {
  const look = LOOK[status]
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={!onClick}
      className={`flex min-h-28 flex-col items-start rounded-2xl border-2 p-4 text-left transition hover:shadow-md disabled:hover:shadow-none ${look.box}`}
    >
      <span className="text-2xl font-semibold text-stone-900">{member.name_roman}</span>
      <span lang="hi" className="text-lg text-stone-500">{member.name_devanagari}</span>
      <span className="mt-auto pt-2 text-sm font-medium text-stone-700">{look.label}</span>
      {showBalances && (
        <span className="text-xs text-stone-500">
          Bachat {rupees(member.savings_total)}{member.loan_principal ? ` · Loan ${rupees(member.loan_principal)}` : ''}
        </span>
      )}
    </button>
  )
}
