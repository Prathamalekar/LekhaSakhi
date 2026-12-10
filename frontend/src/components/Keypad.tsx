import { Keyboard } from 'lucide-react'
import { useState } from 'react'
import type { Amounts } from '../store/types'
import { Button, Card, inputClass } from './ui'

const FIELDS: Array<[keyof Amounts, string]> = [['savings', 'Bachat'], ['repayment', 'Kisht'], ['fine', 'Jurmana']]

/** Number keypad fallback: the same transaction endpoints, with source "keypad", then the same read-back. */
export function Keypad({ usualSavings, hasLoan = true, onSubmit, disabled }: {
  usualSavings: number
  hasLoan?: boolean           // no loan: no kisht, by definition
  onSubmit: (amounts: Amounts) => void
  disabled?: boolean
}) {
  const [values, setValues] = useState<Record<keyof Amounts, string>>({ savings: String(usualSavings), repayment: '', fine: '' })
  const parsed: Amounts = {}
  let valid = true
  for (const [key] of FIELDS) {
    const raw = values[key].trim()
    if (!raw) continue
    if (!/^\d+$/.test(raw)) { valid = false; continue }  // whole rupees only
    parsed[key] = Number(raw)
  }
  const anything = Object.values(parsed).some((v) => (v ?? 0) > 0)

  return (
    <Card className="animate-fade-up">
      <p className="mb-4 flex items-center gap-2 text-lg font-semibold text-stone-800"><Keyboard className="size-5 text-emerald-700" aria-hidden /> Keypad se likhiye (poore rupaye)</p>
      {!hasLoan && <p className="mb-3 text-stone-500">Inka koi loan nahi hai, isliye kisht nahi.</p>}
      <div className="grid gap-3 sm:grid-cols-3">
        {FIELDS.filter(([key]) => hasLoan || key !== 'repayment').map(([key, label]) => (
          <label key={key} className="flex flex-col gap-1 font-medium text-stone-700">
            {label}
            <div className="relative">
              <span className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-xl text-stone-400">₹</span>
              <input inputMode="numeric" pattern="[0-9]*" value={values[key]} placeholder="0"
                onChange={(e) => setValues({ ...values, [key]: e.target.value })}
                className={`${inputClass} pl-8 text-2xl tabular-nums`} />
            </div>
          </label>
        ))}
      </div>
      {!valid && <p className="mt-2 text-rose-700">Sirf poore rupaye likhiye, jaise 100.</p>}
      <Button className="mt-4 w-full" disabled={disabled || !valid || !anything} onClick={() => onSubmit(parsed)}>
        Aage · padh kar sunaiye
      </Button>
    </Card>
  )
}
