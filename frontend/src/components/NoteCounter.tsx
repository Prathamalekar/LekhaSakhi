// The treasurer's note counter: tap + for each note as she counts; it totals itself.
import { Minus, Plus } from 'lucide-react'
import type { NoteCounts } from '../store/types'
import { bump, NOTES, notesTotal } from '../flow/cashCount'
import { inputClass, rupees } from './ui'

export function NoteCounter({ notes, onChange, disabled }: {
  notes: NoteCounts
  onChange: (next: NoteCounts) => void
  disabled?: boolean
}) {
  return (
    <div className="space-y-2">
      {NOTES.map(({ key, value }) => {
        const n = notes[key] ?? 0
        return (
          <div key={key} className="flex items-center gap-3">
            <span className="w-20 rounded-xl bg-emerald-50 py-2 text-center text-lg font-bold text-emerald-900 ring-1 ring-emerald-200">₹{value}</span>
            <button type="button" aria-label={`₹${value} ek kam`} disabled={disabled || n === 0} onClick={() => onChange(bump(notes, key, -1))}
              className="flex size-11 items-center justify-center rounded-xl bg-white ring-1 ring-stone-300 disabled:opacity-40"><Minus className="size-5" /></button>
            <span className="w-10 text-center text-2xl font-bold tabular-nums">{n}</span>
            <button type="button" aria-label={`₹${value} ek aur`} disabled={disabled} onClick={() => onChange(bump(notes, key, 1))}
              className="flex size-11 items-center justify-center rounded-xl bg-emerald-600 text-white shadow disabled:opacity-40"><Plus className="size-5" /></button>
            <span className="ml-auto tabular-nums text-stone-500">{rupees(n * value)}</span>
          </div>
        )
      })}
      <label className="flex items-center gap-3">
        <span className="w-20 rounded-xl bg-amber-50 py-2 text-center text-lg font-bold text-amber-900 ring-1 ring-amber-200">Sikke</span>
        <input inputMode="numeric" pattern="[0-9]*" disabled={disabled} value={notes.coins ? String(notes.coins) : ''}
          onChange={(e) => { const v = e.target.value.trim(); if (/^\d*$/.test(v)) onChange({ ...notes, coins: v ? Number(v) : 0 }) }}
          placeholder="₹ sikkon mein" className={`${inputClass} flex-1 tabular-nums`} />
      </label>
      <p className="flex justify-between border-t border-stone-200 pt-2 text-xl font-bold">
        <span>Kul gina</span><span className="tabular-nums">{rupees(notesTotal(notes))}</span>
      </p>
    </div>
  )
}
