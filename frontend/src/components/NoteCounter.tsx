// The treasurer's note counter: tap + for each note as she counts; it totals itself.
import { Minus, Plus } from 'lucide-react'
import { bump, NOTES, notesTotal } from '../flow/cashCount'
import type { NoteCounts } from '../store/types'
import { inputClass, rupees } from './ui'
import { t as tt } from '../i18n'

export function NoteCounter({ notes, onChange, disabled }: {
  notes: NoteCounts
  onChange: (next: NoteCounts) => void
  disabled?: boolean
}) {
  return (
    <div className="space-y-2.5">
      {NOTES.map(({ key, value }) => {
        const n = notes[key] ?? 0
        return (
          <div key={key} className="flex items-center gap-2.5">
            <span className="w-20 rounded-xl border border-primary/20 bg-sage py-2 text-center text-[1rem] font-bold tabular-nums text-primary-deep">
              ₹{value}
            </span>
            <button
              type="button"
              aria-label={tt('₹{0} ek kam', value)}
              disabled={disabled || n === 0}
              onClick={() => onChange(bump(notes, key, -1))}
              className="flex size-12 shrink-0 items-center justify-center rounded-xl border border-line bg-surface text-ink hover:bg-sage/40 disabled:opacity-40"
            >
              <Minus className="size-5" aria-hidden />
            </button>
            <span className="w-10 text-center text-[1.375rem] font-bold tabular-nums text-ink">{n}</span>
            <button
              type="button"
              aria-label={tt('₹{0} ek aur', value)}
              disabled={disabled}
              onClick={() => onChange(bump(notes, key, 1))}
              className="flex size-12 shrink-0 items-center justify-center rounded-xl bg-primary text-surface shadow-[var(--shadow-card)] hover:bg-primary-deep disabled:opacity-40"
            >
              <Plus className="size-5" aria-hidden />
            </button>
            <span className="ml-auto text-[1rem] font-semibold tabular-nums text-ink-soft">{rupees(n * value)}</span>
          </div>
        )
      })}
      <label className="flex items-center gap-2.5">
        <span className="w-20 rounded-xl border border-turmeric/40 bg-turmeric-soft py-2 text-center text-[1rem] font-bold text-ink">
          {tt('Sikke')}
        </span>
        <input
          inputMode="numeric"
          pattern="[0-9]*"
          disabled={disabled}
          value={notes.coins ? String(notes.coins) : ''}
          onChange={(e) => {
            const v = e.target.value.trim()
            if (/^\d*$/.test(v)) onChange({ ...notes, coins: v ? Number(v) : 0 })
          }}
          placeholder={tt('₹ sikkon mein')}
          className={`${inputClass} flex-1 tabular-nums`}
        />
      </label>
      <p className="flex justify-between border-t border-line pt-3 text-[1.25rem] font-bold text-ink">
        <span>{tt('Kul gina')}</span>
        <span className="tabular-nums text-primary">{rupees(notesTotal(notes))}</span>
      </p>
    </div>
  )
}
