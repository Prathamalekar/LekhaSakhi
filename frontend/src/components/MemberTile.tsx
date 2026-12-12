import { ChevronRight } from 'lucide-react'
import type { Member, MemberStatus } from '../store/types'
import { Avatar } from './Avatar'
import { Badge, rupees } from './ui'

const LOOK: Record<MemberStatus, { ring: string; badge: 'stone' | 'green' | 'amber' | 'sky' | 'rose'; label: string }> = {
  waiting: { ring: 'ring-stone-200 hover:ring-emerald-400', badge: 'stone', label: 'Baari baaki' },
  pending: { ring: 'ring-sky-300 hover:ring-sky-500', badge: 'sky', label: 'Adhoora' },
  confirmed: { ring: 'ring-emerald-400 bg-emerald-50/80', badge: 'green', label: 'Ho gaya ✓' },
  recheck: { ring: 'ring-amber-400 bg-amber-50/80', badge: 'amber', label: 'Dobara dekhein' },
  absent: { ring: 'ring-stone-200 opacity-60', badge: 'stone', label: 'Nahi aayi' },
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
      className={`group flex animate-pop items-center gap-3 rounded-3xl bg-white p-4 text-left shadow-sm ring-2 transition
        enabled:hover:-translate-y-0.5 enabled:hover:shadow-md disabled:cursor-default ${look.ring}`}
    >
      <Avatar name={member.name_roman} />
      <span className="min-w-0 flex-1">
        <span className="block truncate text-xl font-semibold text-stone-900">{member.name_roman}</span>
        {member.name_devanagari !== member.name_roman && (
          <span lang="hi" className="block truncate text-stone-500">{member.name_devanagari}</span>
        )}
        <span className="mt-1.5 flex flex-wrap items-center gap-2">
          <Badge tone={look.badge}>{look.label}</Badge>
          {showBalances && member.loan_principal > 0 && <span className="text-xs text-stone-500">Loan {rupees(member.loan_principal)}</span>}
        </span>
      </span>
      {onClick && <ChevronRight className="size-5 text-stone-300 transition group-hover:translate-x-0.5 group-hover:text-emerald-600" aria-hidden />}
    </button>
  )
}
