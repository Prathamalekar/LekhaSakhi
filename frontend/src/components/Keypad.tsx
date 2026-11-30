import { useState } from 'react'
import type { Amounts } from '../api/types'
import { Button } from './ui'

const FIELDS: Array<[keyof Amounts, string]> = [['savings', 'Bachat'], ['repayment', 'Kisht'], ['fine', 'Jurmana']]

/** Number keypad fallback: the same transaction endpoints, with source "keypad", then the same read-back. */
export function Keypad({ usualSavings, onSubmit, disabled }: {
  usualSavings: number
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
    <div className="rounded-3xl bg-white p-5 shadow-sm ring-1 ring-stone-200">
      <p className="mb-3 text-lg font-semibold text-stone-700">Keypad se likhiye (poore rupaye)</p>
      <div className="grid gap-3 sm:grid-cols-3">
        {FIELDS.map(([key, label]) => (
          <label key={key} className="flex flex-col gap-1 text-stone-700">
            {label}
            <input
              inputMode="numeric"
              pattern="[0-9]*"
              value={values[key]}
              onChange={(e) => setValues({ ...values, [key]: e.target.value })}
              className="rounded-xl border border-stone-300 px-3 py-3 text-2xl tabular-nums"
              placeholder="0"
            />
          </label>
        ))}
      </div>
      {!valid && <p className="mt-2 text-rose-700">Sirf poore rupaye likhiye, jaise 100.</p>}
      <Button className="mt-4 w-full" disabled={disabled || !valid || !anything} onClick={() => onSubmit(parsed)}>
        Aage · padh kar sunaiye
      </Button>
    </div>
  )
}
