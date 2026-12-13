// Restyled Keypad fallback (section 6): whole rupees only, with optional "Mic se phir boliye" return.
import { Keyboard, Mic } from 'lucide-react'
import { useState } from 'react'
import type { Amounts } from '../store/types'
import { Button, Card, inputClass } from './ui'
import { t as tt } from '../i18n'

const FIELDS: Array<[keyof Amounts, string]> = [['savings', 'Bachat'], ['repayment', 'Kisht'], ['fine', 'Jurmana']]

export function Keypad({ usualSavings, hasLoan = true, onSubmit, onBackToMic, disabled }: {
  usualSavings: number
  hasLoan?: boolean
  onSubmit: (amounts: Amounts) => void
  onBackToMic?: () => void
  disabled?: boolean
}) {
  const [values, setValues] = useState<Record<keyof Amounts, string>>({ savings: String(usualSavings), repayment: '', fine: '' })
  const parsed: Amounts = {}
  let valid = true
  for (const [key] of FIELDS) {
    const raw = values[key].trim()
    if (!raw) continue
    if (!/^\d+$/.test(raw)) { valid = false; continue }
    parsed[key] = Number(raw)
  }
  const anything = Object.values(parsed).some((v) => (v ?? 0) > 0)

  return (
    <Card className="animate-fade-up space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="flex items-center gap-2 text-[1.125rem] font-semibold text-ink">
          <Keyboard className="size-5 text-primary" aria-hidden />
          {tt('Keypad se likhiye (poore rupaye)')}
        </p>
        {onBackToMic && (
          <Button kind="ghost" icon={Mic} disabled={disabled} onClick={onBackToMic}>
            {tt('Mic se phir boliye')}
          </Button>
        )}
      </div>

      {!hasLoan && <p className="text-[0.9375rem] text-ink-soft">{tt('Inka koi loan nahi hai, isliye kisht nahi.')}</p>}

      <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-3">
        {FIELDS.filter(([key]) => hasLoan || key !== 'repayment').map(([key, label]) => (
          <label key={key} className="flex flex-col gap-1.5 text-[1rem] font-semibold text-ink">
            <span>{tt(label)}</span>
            <div className="relative">
              <span className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-[1.25rem] font-semibold text-ink-soft">₹</span>
              <input
                inputMode="numeric"
                pattern="[0-9]*"
                value={values[key]}
                placeholder="0"
                onChange={(e) => setValues({ ...values, [key]: e.target.value })}
                className={`${inputClass} pl-9 text-[1.5rem] font-bold tabular-nums`}
              />
            </div>
          </label>
        ))}
      </div>

      {!valid && <p className="text-[0.9375rem] font-medium text-out">{tt('Sirf poore rupaye likhiye, jaise 100.')}</p>}

      <Button className="w-full" disabled={disabled || !valid || !anything} onClick={() => onSubmit(parsed)}>
        {tt('Aage · padh kar sunaiye')}
      </Button>
    </Card>
  )
}
