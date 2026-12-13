// Calm summary card for financial totals (section 3.4 & section 5).
// Supports tap-to-speak with an accessible aria-label in words, and never relies on colour alone.
import { ArrowDownLeft, ArrowUpRight, Volume2 } from 'lucide-react'
import type { ReactNode } from 'react'
import { rupees } from '../design/tokens'
import { Card } from './ui'
import { t as tt } from '../i18n'

export interface SummaryMetric {
  label: string
  amount: number
  direction: 'in' | 'out' | 'neutral'
  wordLabel?: string
  ariaLabel?: string
  onSpeak?: () => void
}

export function SummaryCard({
  title,
  period,
  mainAmount,
  mainSubtitle,
  mainAriaLabel,
  onSpeakMain,
  metrics,
  footer,
}: {
  title: string
  period?: string
  mainAmount: number
  mainSubtitle?: string
  mainAriaLabel?: string
  onSpeakMain?: () => void
  metrics?: SummaryMetric[]
  footer?: ReactNode
}) {
  return (
    <Card className="space-y-4">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <p className="text-[0.9375rem] font-medium text-ink-soft">{tt(title)}</p>
          {onSpeakMain ? (
            <button
              type="button"
              onClick={onSpeakMain}
              aria-label={mainAriaLabel ?? `${title} ${rupees(mainAmount)}`}
              className="group mt-1 inline-flex items-baseline gap-2 rounded-xl text-left transition hover:text-primary"
            >
              <span className="text-[2rem] font-bold leading-tight tabular-nums text-ink group-hover:text-primary">
                {rupees(mainAmount)}
              </span>
              <Volume2 className="size-5 shrink-0 text-primary" aria-hidden />
            </button>
          ) : (
            <p className="mt-1 text-[2rem] font-bold leading-tight tabular-nums text-ink">{rupees(mainAmount)}</p>
          )}
          {mainSubtitle && <p className="mt-1 text-[0.9375rem] text-ink-soft">{tt(mainSubtitle)}</p>}
        </div>
        {period && (
          <span className="shrink-0 rounded-full bg-sage px-3 py-1 text-[0.875rem] font-semibold text-primary-deep">
            {tt(period)}
          </span>
        )}
      </div>

      {metrics && metrics.length > 0 && (
        <div className="grid grid-cols-2 gap-3 border-t border-line pt-3.5">
          {metrics.map((m) => {
            const Icon = m.direction === 'in' ? ArrowDownLeft : m.direction === 'out' ? ArrowUpRight : null
            const color =
              m.direction === 'in' ? 'text-in' : m.direction === 'out' ? 'text-out' : 'text-ink'
            const inner = (
              <>
                <span className="flex items-center gap-1.5 text-[0.875rem] font-medium text-ink-soft">
                  {Icon && <Icon className={`size-4 shrink-0 ${color}`} aria-hidden />}
                  <span className="truncate">{tt(m.label)}</span>
                  {m.onSpeak && <Volume2 className="ml-auto size-4 shrink-0 text-primary/70" aria-hidden />}
                </span>
                <span className={`mt-1 block text-[1.375rem] font-bold tabular-nums ${color}`}>
                  {m.direction === 'in' ? '+' : m.direction === 'out' ? '−' : ''}
                  {rupees(m.amount)}
                </span>
                {m.wordLabel && <span className="block text-[0.8125rem] text-ink-soft">{tt(m.wordLabel)}</span>}
              </>
            )
            return m.onSpeak ? (
              <button
                key={m.label}
                type="button"
                onClick={m.onSpeak}
                aria-label={m.ariaLabel ?? `${m.label} ${rupees(m.amount)}`}
                className="min-h-[4rem] rounded-2xl bg-ivory/75 p-3 text-left transition hover:bg-sage/50"
              >
                {inner}
              </button>
            ) : (
              <div key={m.label} className="rounded-2xl bg-ivory/75 p-3">
                {inner}
              </div>
            )
          })}
        </div>
      )}

      {footer}
    </Card>
  )
}
