// Lekha Sakhi design tokens (section 3 of docs/design/UI_REDESIGN_PROMPT.md).
// Colours match @theme variables in src/index.css so components never hard-code hex values.
import { formatRupees } from '../voice/readback'

export const COLORS = {
  primary: 'var(--color-primary)',
  primaryDeep: 'var(--color-primary-deep)',
  ivory: 'var(--color-ivory)',
  surface: 'var(--color-surface)',
  sage: 'var(--color-sage)',
  turmeric: 'var(--color-turmeric)',
  turmericSoft: 'var(--color-turmeric-soft)',
  ink: 'var(--color-ink)',
  inkSoft: 'var(--color-ink-soft)',
  line: 'var(--color-line)',
  in: 'var(--color-in)',
  inSoft: 'var(--color-in-soft)',
  out: 'var(--color-out)',
  outSoft: 'var(--color-out-soft)',
} as const

export const TYPE = {
  screenTitle: 'text-[1.5rem] sm:text-[1.75rem] font-semibold leading-tight tracking-tight text-ink',
  cardTitle: 'text-[1.125rem] sm:text-[1.25rem] font-semibold leading-snug text-ink',
  body: 'text-[1rem] sm:text-[1.0625rem] font-normal leading-relaxed text-ink',
  helper: 'text-[0.875rem] sm:text-[0.9375rem] font-normal leading-normal text-ink-soft',
  amount: 'text-[1.75rem] sm:text-[2rem] font-bold leading-none tabular-nums',
} as const

/** Shared input styling: 14px radius, >= 48px touch height, accessible focus ring. */
export const inputClass =
  'w-full min-h-12 rounded-[0.875rem] border border-line bg-surface px-3.5 py-2.5 text-[1rem] text-ink placeholder:text-ink-soft/75 transition duration-150 ease-out focus:border-primary focus:ring-2 focus:ring-primary/20 outline-none disabled:bg-ivory disabled:text-ink-soft'

/** 150000 -> "₹1,50,000" via voice/readback.formatRupees (Indian grouping, whole rupees only). */
export function rupees(n: number | null | undefined): string {
  const value = typeof n === 'number' && Number.isFinite(n) ? Math.trunc(n) : 0
  return formatRupees(value)
}
