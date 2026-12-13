// Shared UI primitives built strictly on design tokens (src/index.css @theme & src/design/tokens.ts).
import { AlertCircle, type LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'
import { formatRupees } from '../voice/readback'
import { t as tt } from '../i18n'

/** 150000 -> "₹1,50,000" (display only; Indian grouping via voice/readback.formatRupees). */
export function rupees(n: number | null | undefined): string {
  const value = typeof n === 'number' && Number.isFinite(n) ? Math.trunc(n) : 0
  return formatRupees(value)
}

export const inputClass =
  'w-full min-h-12 rounded-[0.875rem] border border-line bg-surface px-3.5 py-2.5 text-[1rem] text-ink placeholder:text-ink-soft/75 transition duration-150 ease-out focus:border-primary focus:ring-2 focus:ring-primary/20 outline-none disabled:bg-ivory disabled:text-ink-soft'

type Kind = 'primary' | 'secondary' | 'yes' | 'no' | 'ghost' | 'danger' | 'accent'

const KIND: Record<Kind, string> = {
  primary: 'bg-primary text-surface shadow-[var(--shadow-card)] hover:bg-primary-deep active:bg-primary-deep',
  accent: 'bg-turmeric text-ink shadow-[var(--shadow-card)] hover:brightness-95 active:brightness-90',
  secondary: 'bg-surface text-ink border border-line shadow-[var(--shadow-card)] hover:bg-sage/40 active:bg-sage/70',
  yes: 'bg-in text-surface shadow-[var(--shadow-card)] hover:bg-primary-deep active:bg-primary-deep',
  no: 'bg-out text-surface shadow-[var(--shadow-card)] hover:brightness-95 active:brightness-90',
  ghost: 'text-ink-soft hover:bg-sage/50 hover:text-ink active:bg-sage',
  danger: 'bg-surface text-out border border-out/35 hover:bg-out-soft active:bg-out-soft',
}

export function Button({ children, onClick, kind = 'primary', icon: Icon, disabled, className = '', type = 'button', ariaLabel }: {
  children?: ReactNode
  onClick?: () => void
  kind?: Kind
  icon?: LucideIcon
  disabled?: boolean
  className?: string
  type?: 'button' | 'submit'
  ariaLabel?: string
}) {
  return (
    <button
      type={type}
      onClick={onClick}
      disabled={disabled}
      aria-label={ariaLabel && tt(ariaLabel)}
      className={`inline-flex min-h-[3.25rem] items-center justify-center gap-2 rounded-2xl px-5 py-3 text-[1.0625rem] font-semibold transition duration-150 ease-out
        active:scale-[0.99] disabled:cursor-not-allowed disabled:opacity-50 disabled:active:scale-100 ${KIND[kind]} ${className}`}
    >
      {Icon && <Icon className="size-5 shrink-0" aria-hidden />}
      {children}
    </button>
  )
}

export function Card({ children, className = '' }: { children: ReactNode; className?: string }) {
  return (
    <div className={`min-w-0 rounded-[1.125rem] border border-line bg-surface p-5 shadow-[var(--shadow-card)] ${className}`}>
      {children}
    </div>
  )
}

export type BadgeTone = 'stone' | 'green' | 'amber' | 'sky' | 'rose' | 'primary' | 'turmeric'

const BADGE_TONES: Record<BadgeTone, string> = {
  stone: 'bg-ivory text-ink-soft border border-line',
  green: 'bg-in-soft text-in',
  primary: 'bg-sage text-primary',
  amber: 'bg-turmeric-soft text-ink border border-turmeric/40',
  turmeric: 'bg-turmeric text-ink',
  sky: 'bg-sage text-primary-deep',
  rose: 'bg-out-soft text-out',
}

export function Badge({ children, tone = 'stone', className = '' }: {
  children: ReactNode
  tone?: BadgeTone
  className?: string
}) {
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[0.875rem] font-semibold leading-snug ${BADGE_TONES[tone]} ${className}`}>
      {children}
    </span>
  )
}

export function Stat({ label, value, icon: Icon, tone = 'emerald' }: {
  label: string
  value: ReactNode
  icon: LucideIcon
  tone?: 'emerald' | 'amber' | 'sky' | 'violet'
}) {
  const tones = {
    emerald: 'bg-sage text-primary',
    amber: 'bg-turmeric-soft text-ink',
    sky: 'bg-in-soft text-in',
    violet: 'bg-sage text-primary-deep',
  }
  return (
    <Card className="flex flex-col gap-2 p-3.5 sm:flex-row sm:items-center sm:gap-4 sm:p-5">
      <div className="flex items-center gap-2.5 sm:contents">
        <span className={`flex size-10 shrink-0 items-center justify-center rounded-xl sm:size-12 sm:rounded-2xl ${tones[tone]}`}>
          <Icon className="size-5 sm:size-6" aria-hidden />
        </span>
        <p className="min-w-0 flex-1 text-[0.875rem] font-medium leading-snug text-ink-soft sm:hidden">{tt(label)}</p>
      </div>
      <div className="min-w-0">
        <p className="hidden text-[0.875rem] font-normal text-ink-soft sm:block">{tt(label)}</p>
        <p className="text-[1.375rem] font-bold leading-tight tabular-nums text-ink sm:text-[1.5rem]">{value}</p>
      </div>
    </Card>
  )
}

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="flex flex-col gap-1.5">
      <span className="text-[1rem] font-semibold text-ink">{tt(label)}</span>
      {children}
      {hint && <span className="text-[0.875rem] leading-normal text-ink-soft">{tt(hint)}</span>}
    </label>
  )
}

export function ErrorNote({ children }: { children: ReactNode }) {
  if (!children) return null
  return (
    <div role="alert" className="animate-fade-up flex items-start gap-2.5 rounded-2xl border border-out/30 bg-out-soft p-4 text-[1rem] text-out">
      <AlertCircle className="mt-0.5 size-5 shrink-0" aria-hidden />
      <p className="min-w-0 flex-1">{typeof children === 'string' ? tt(children) : children}</p>
    </div>
  )
}
