// Shared building blocks: buttons, cards, badges, stats, and rupee formatting (display only).
import type { LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'

const inr = new Intl.NumberFormat('en-IN')

/** 150000 -> "₹1,50,000" (display only; all maths happens on the server). */
export function rupees(n: number | null | undefined): string {
  return `₹${inr.format(n ?? 0)}`
}

type Kind = 'primary' | 'secondary' | 'yes' | 'no' | 'ghost' | 'danger' | 'accent'

const KIND: Record<Kind, string> = {
  primary: 'bg-emerald-700 text-white shadow-lg shadow-emerald-900/20 hover:bg-emerald-800',
  accent: 'bg-gradient-to-r from-amber-500 to-orange-500 text-white shadow-lg shadow-orange-900/20 hover:from-amber-600 hover:to-orange-600',
  secondary: 'bg-white text-stone-800 ring-1 ring-stone-200 shadow-sm hover:bg-stone-50',
  yes: 'bg-emerald-600 text-white shadow-lg shadow-emerald-900/20 hover:bg-emerald-700',
  no: 'bg-rose-600 text-white shadow-lg shadow-rose-900/20 hover:bg-rose-700',
  ghost: 'text-stone-600 hover:bg-stone-900/5',
  danger: 'bg-white text-rose-700 ring-1 ring-rose-200 hover:bg-rose-50',
}

export function Button({ children, onClick, kind = 'primary', icon: Icon, disabled, className = '', type = 'button' }: {
  children?: ReactNode
  onClick?: () => void
  kind?: Kind
  icon?: LucideIcon
  disabled?: boolean
  className?: string
  type?: 'button' | 'submit'
}) {
  return (
    <button
      type={type}
      onClick={onClick}
      disabled={disabled}
      className={`inline-flex items-center justify-center gap-2 rounded-2xl px-5 py-3 text-lg font-semibold transition
        active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-50 disabled:active:scale-100 ${KIND[kind]} ${className}`}
    >
      {Icon && <Icon className="size-5 shrink-0" aria-hidden />}
      {children}
    </button>
  )
}

export function Card({ children, className = '' }: { children: ReactNode; className?: string }) {
  return <div className={`rounded-3xl bg-white/90 p-5 shadow-sm ring-1 ring-stone-200/70 backdrop-blur ${className}`}>{children}</div>
}

export function Badge({ children, tone = 'stone' }: { children: ReactNode; tone?: 'stone' | 'green' | 'amber' | 'sky' | 'rose' }) {
  const tones = {
    stone: 'bg-stone-100 text-stone-700',
    green: 'bg-emerald-100 text-emerald-800',
    amber: 'bg-amber-100 text-amber-900',
    sky: 'bg-sky-100 text-sky-800',
    rose: 'bg-rose-100 text-rose-800',
  }
  return <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-sm font-semibold ${tones[tone]}`}>{children}</span>
}

export function Stat({ label, value, icon: Icon, tone = 'emerald' }: {
  label: string
  value: ReactNode
  icon: LucideIcon
  tone?: 'emerald' | 'amber' | 'sky' | 'violet'
}) {
  const tones = {
    emerald: 'bg-emerald-100 text-emerald-700',
    amber: 'bg-amber-100 text-amber-700',
    sky: 'bg-sky-100 text-sky-700',
    violet: 'bg-violet-100 text-violet-700',
  }
  return (
    <Card className="flex items-center gap-3 p-4 sm:gap-4 sm:p-5">
      <span className={`flex size-10 shrink-0 items-center justify-center rounded-2xl sm:size-12 ${tones[tone]}`}>
        <Icon className="size-5 sm:size-6" aria-hidden />
      </span>
      <div className="min-w-0">
        <p className="text-sm text-stone-500">{label}</p>
        <p className="truncate text-xl font-bold tabular-nums text-stone-900 sm:text-2xl">{value}</p>
      </div>
    </Card>
  )
}

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="flex flex-col gap-1.5">
      <span className="font-medium text-stone-700">{label}</span>
      {children}
      {hint && <span className="text-sm text-stone-500">{hint}</span>}
    </label>
  )
}

export const inputClass =
  'w-full rounded-xl border border-stone-300 bg-white px-3.5 py-3 text-lg outline-none transition focus:border-emerald-500 focus:ring-4 focus:ring-emerald-500/15'

export function ErrorNote({ children }: { children: ReactNode }) {
  if (!children) return null
  return <p role="alert" className="animate-fade-up rounded-2xl bg-rose-50 p-4 text-rose-900 ring-1 ring-rose-200">{children}</p>
}
