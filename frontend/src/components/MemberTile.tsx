import { ChevronRight, Home } from 'lucide-react'
import type { Member, MemberStatus } from '../store/types'
import { Avatar } from './Avatar'
import { Badge, rupees, type BadgeTone } from './ui'
import { t as tt } from '../i18n'

const LOOK: Record<MemberStatus, { frame: string; badge: BadgeTone; label: string }> = {
  waiting: { frame: 'border-line bg-surface hover:border-primary/50', badge: 'stone', label: 'Baari baaki' },
  pending: { frame: 'border-primary/50 bg-sage/35 hover:border-primary', badge: 'primary', label: 'Adhoora' },
  confirmed: { frame: 'border-in/50 bg-in-soft/60', badge: 'green', label: 'Ho gaya ✓' },
  recheck: { frame: 'border-turmeric bg-turmeric-soft/65', badge: 'amber', label: 'Dobara dekhein' },
  absent: { frame: 'border-line bg-ivory opacity-75', badge: 'stone', label: 'Nahi aayi' },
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
      className={`group flex min-h-[5.5rem] animate-pop items-center gap-3.5 rounded-[1.125rem] border-2 p-4 text-left shadow-[var(--shadow-card)] transition duration-150
        enabled:hover:-translate-y-0.5 disabled:cursor-default ${look.frame}`}
    >
      <div className="relative shrink-0">
        <Avatar name={member.name_roman} />
        {status === 'absent' && (
          <span
            aria-hidden
            className="absolute -bottom-1 -right-1 flex size-5 items-center justify-center rounded-full border border-line bg-surface text-ink-soft"
          >
            <Home className="size-3" />
          </span>
        )}
      </div>
      <span className="min-w-0 flex-1">
        <span className="block truncate text-[1.125rem] font-semibold text-ink">{member.name_roman}</span>
        {member.name_devanagari !== member.name_roman && (
          <span lang="hi" className="block truncate text-[0.9375rem] text-ink-soft">{member.name_devanagari}</span>
        )}
        <span className="mt-1.5 flex flex-wrap items-center gap-2">
          <Badge tone={look.badge}>{tt(look.label)}</Badge>
          {showBalances && member.loan_principal > 0 && (
            <span className="text-[0.8125rem] font-medium tabular-nums text-ink-soft">
              {tt('Loan')} {rupees(member.loan_principal)}
            </span>
          )}
        </span>
      </span>
      {onClick && (
        <ChevronRight
          className="size-5 shrink-0 text-ink-soft/60 transition group-hover:translate-x-0.5 group-hover:text-primary"
          aria-hidden
        />
      )}
    </button>
  )
}
