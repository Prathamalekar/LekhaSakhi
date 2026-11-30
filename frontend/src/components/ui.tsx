// Small shared helpers for the screens.
import type { ReactNode } from 'react'

const inr = new Intl.NumberFormat('en-IN')

/** 150000 -> "₹1,50,000" (display only; all maths happens on the server). */
export function rupees(n: number | null | undefined): string {
  return `₹${inr.format(n ?? 0)}`
}

export function Button({ children, onClick, kind = 'primary', disabled, className = '' }: {
  children: ReactNode
  onClick?: () => void
  kind?: 'primary' | 'secondary' | 'yes' | 'no' | 'ghost'
  disabled?: boolean
  className?: string
}) {
  const styles = {
    primary: 'bg-emerald-700 text-white hover:bg-emerald-800',
    secondary: 'bg-white text-stone-800 border border-stone-300 hover:bg-stone-50',
    yes: 'bg-emerald-600 text-white hover:bg-emerald-700',
    no: 'bg-rose-600 text-white hover:bg-rose-700',
    ghost: 'text-stone-600 hover:bg-stone-100',
  }[kind]
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className={`rounded-2xl px-5 py-3 text-lg font-semibold transition disabled:cursor-not-allowed disabled:opacity-50 ${styles} ${className}`}
    >
      {children}
    </button>
  )
}
