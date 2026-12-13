// Reusable transaction / entry list item (section 3.4).
// Always pairs colour with a direction word ("Jama", "Kharch", "Baaki") and an arrow/sign.
import { ArrowDownLeft, ArrowUpRight, ChevronRight, type LucideIcon } from 'lucide-react'
import { rupees } from '../design/tokens'
import { SyncBadge, type SyncState } from './SyncBadge'
import { t as tt } from '../i18n'

export function EntryRow({
  icon: Icon,
  title,
  subtitle,
  date,
  amount,
  direction,
  directionWord,
  syncState,
  onClick,
}: {
  icon?: LucideIcon
  title: string
  subtitle?: string
  date?: string
  amount: number
  direction: 'in' | 'out' | 'neutral'
  directionWord: string
  syncState?: SyncState
  onClick?: () => void
}) {
  const DefaultIcon = direction === 'out' ? ArrowUpRight : ArrowDownLeft
  const DisplayIcon = Icon ?? DefaultIcon
  const iconTone =
    direction === 'in'
      ? 'bg-in-soft text-in'
      : direction === 'out'
        ? 'bg-out-soft text-out'
        : 'bg-sage text-primary'
  const amountTone =
    direction === 'in' ? 'text-in' : direction === 'out' ? 'text-out' : 'text-ink'
  const sign = direction === 'in' ? '+' : direction === 'out' ? '−' : ''

  const content = (
    <>
      <span className={`flex size-11 shrink-0 items-center justify-center rounded-2xl ${iconTone}`}>
        <DisplayIcon className="size-5" aria-hidden />
      </span>
      <span className="min-w-0 flex-1 text-left">
        <span className="block truncate text-[1rem] font-semibold text-ink">{tt(title)}</span>
        <span className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[0.875rem] text-ink-soft">
          {subtitle && <span className="truncate">{tt(subtitle)}</span>}
          {date && <span className="tabular-nums">{date}</span>}
        </span>
        {syncState && <SyncBadge state={syncState} className="mt-1.5" />}
      </span>
      <span className="shrink-0 text-right">
        <span className={`block text-[1.125rem] font-bold tabular-nums ${amountTone}`}>
          {sign}
          {rupees(amount)}
        </span>
        <span className="block text-[0.8125rem] font-medium text-ink-soft">{tt(directionWord)}</span>
      </span>
      {onClick && <ChevronRight className="size-5 shrink-0 text-ink-soft/60" aria-hidden />}
    </>
  )

  if (onClick) {
    return (
      <button
        type="button"
        onClick={onClick}
        className="flex min-h-[4.25rem] w-full items-center gap-3 rounded-[1.125rem] border border-line bg-surface px-4 py-3 shadow-[var(--shadow-card)] transition duration-150 hover:border-primary/40 hover:bg-sage/20"
      >
        {content}
      </button>
    )
  }

  return (
    <div className="flex min-h-[4.25rem] items-center gap-3 rounded-[1.125rem] border border-line bg-surface px-4 py-3 shadow-[var(--shadow-card)]">
      {content}
    </div>
  )
}
