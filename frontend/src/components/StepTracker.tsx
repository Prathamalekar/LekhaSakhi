// Turn progress bar at top of meeting turn (section 2 & section 5).
import { Check } from 'lucide-react'
import type { Mode } from '../flow/states'
import { t as tt } from '../i18n'

const STEPS = ['Rakam boliye', 'Padh kar sunaya', '"Haan"', 'Darj']

function current(mode: Mode, hasPending: boolean): number {
  if (mode === 'done') return 4
  if (mode === 'readback' || mode === 'which_field' || mode === 'correct_amount') return hasPending ? 2 : 1
  if (mode === 'confirm_guess') return 1
  return 0
}

/** Where this member's turn is: speak -> read back -> "haan" -> saved. */
export function StepTracker({ mode, hasPending }: { mode: Mode; hasPending: boolean }) {
  const at = current(mode, hasPending)
  return (
    <ol className="flex items-center gap-1.5 sm:gap-3" aria-label={tt('Baari ke charan')}>
      {STEPS.map((label, i) => {
        const done = i < at
        const now = i === at
        return (
          <li key={label} className="flex flex-1 items-center gap-1.5 sm:gap-2.5">
            <span
              className={`flex size-8 shrink-0 items-center justify-center rounded-full text-[0.875rem] font-bold transition ${
                done
                  ? 'bg-primary text-surface'
                  : now
                    ? 'bg-turmeric text-ink ring-4 ring-turmeric-soft'
                    : 'border border-line bg-surface text-ink-soft'
              }`}
            >
              {done ? <Check className="size-4" aria-hidden /> : i + 1}
            </span>
            <span className={`hidden text-[0.875rem] font-semibold md:inline ${now ? 'text-ink' : 'text-ink-soft'}`}>
              {tt(label)}
            </span>
            {i < STEPS.length - 1 && (
              <span className={`h-0.5 flex-1 rounded ${done ? 'bg-primary' : 'bg-line'}`} />
            )}
          </li>
        )
      })}
    </ol>
  )
}
