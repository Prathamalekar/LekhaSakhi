import { Check } from 'lucide-react'
import type { Mode } from '../flow/states'

const STEPS = ['Rakam boliye', 'Padh kar sunaya', '"Haan"', 'Darj']

function current(mode: Mode, hasPending: boolean): number {
  if (mode === 'done') return 4
  if (mode === 'readback' || mode === 'which_field' || mode === 'correct_amount') return hasPending ? 2 : 1
  if (mode === 'confirm_guess') return 1
  return 0
}

/** Where this member's turn is: speak → read back → "haan" → saved. */
export function StepTracker({ mode, hasPending }: { mode: Mode; hasPending: boolean }) {
  const at = current(mode, hasPending)
  return (
    <ol className="flex items-center gap-1.5 sm:gap-3" aria-label="Turn progress">
      {STEPS.map((label, i) => {
        const done = i < at
        const now = i === at
        return (
          <li key={label} className="flex flex-1 items-center gap-1.5 sm:gap-3">
            <span className={`flex size-8 shrink-0 items-center justify-center rounded-full text-sm font-bold transition
              ${done ? 'bg-emerald-600 text-white' : now ? 'bg-amber-400 text-amber-950 ring-4 ring-amber-200' : 'bg-stone-200 text-stone-500'}`}>
              {done ? <Check className="size-4" aria-hidden /> : i + 1}
            </span>
            <span className={`hidden text-sm font-medium md:inline ${now ? 'text-stone-900' : 'text-stone-500'}`}>{label}</span>
            {i < STEPS.length - 1 && <span className={`h-0.5 flex-1 rounded ${done ? 'bg-emerald-500' : 'bg-stone-200'}`} />}
          </li>
        )
      })}
    </ol>
  )
}
