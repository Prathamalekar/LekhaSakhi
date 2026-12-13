// Honest disabled placeholder for features coming later (section 9).
// Reads from the single registry in src/design/futureActions.ts.
import { FUTURE_ACTIONS, type FutureActionId } from '../design/futureActions'
import { t as tt } from '../i18n'

export function FutureAction({ id, variant = 'tile', className = '' }: {
  id: FutureActionId
  variant?: 'tile' | 'row'
  className?: string
}) {
  const spec = FUTURE_ACTIONS[id]
  if (!spec) return null                 // shipped (or never planned): nothing to promise
  const Icon = spec.icon

  if (variant === 'row') {
    return (
      <button
        type="button"
        disabled
        aria-disabled="true"
        className={`flex min-h-[3.5rem] w-full cursor-not-allowed items-center gap-3 rounded-2xl border border-line bg-sage/45 px-4 py-3 text-left text-ink-soft ${className}`}
      >
        <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-sage text-ink-soft">
          <Icon className="size-5" aria-hidden />
        </span>
        <span className="min-w-0 flex-1 text-[1rem] font-medium leading-snug">{tt(spec.label)}</span>
        <span className="shrink-0 rounded-full bg-turmeric px-2.5 py-0.5 text-[0.8125rem] font-semibold text-ink">
          {tt('Jald')}
        </span>
      </button>
    )
  }

  return (
    <button
      type="button"
      disabled
      aria-disabled="true"
      className={`flex min-h-[4rem] cursor-not-allowed items-center justify-between gap-2 rounded-2xl border border-line bg-sage/45 px-4 py-3 text-left text-ink-soft ${className}`}
    >
      <span className="flex min-w-0 items-center gap-2.5">
        <Icon className="size-5 shrink-0 text-ink-soft" aria-hidden />
        <span className="text-[1rem] font-medium leading-snug break-words">{tt(spec.label)}</span>
      </span>
      <span className="shrink-0 rounded-full bg-turmeric px-2 py-0.5 text-[0.75rem] font-semibold text-ink">
        {tt('Jald')}
      </span>
    </button>
  )
}
