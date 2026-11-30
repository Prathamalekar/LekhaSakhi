import { MessageSquareText, Sparkles } from 'lucide-react'
import { useState } from 'react'
import { Button, inputClass } from './ui'

const SAMPLES: Record<string, string[]> = {
  amounts: ['सौ बचत, पाँच सौ किस्त', 'बचत सौ, किस्त डेढ़ सौ', 'पाँच सौ', 'sau bachat'],
  yes_no: ['हाँ', 'नहीं'],
  field: ['किस्त', 'बचत'],
  one_amount: ['चार सौ', 'डेढ़ सौ'],
  cash_count: ['नौ सौ पचास', 'aath sau pachaas'],
}

/** A clearly labelled demo helper: type or pick a sentence and it drives the same flow as speech. */
export function TryWithoutMic({ expect, onSend, disabled }: {
  expect: string | null
  onSend: (text: string) => void
  disabled?: boolean
}) {
  const [text, setText] = useState('')
  const samples = SAMPLES[expect ?? 'amounts'] ?? []
  const send = (t: string) => { onSend(t); setText('') }
  return (
    <div className="animate-fade-up rounded-3xl border border-dashed border-violet-300 bg-violet-50/80 p-4">
      <p className="mb-3 flex items-center gap-2 text-sm font-semibold uppercase tracking-wide text-violet-800">
        <Sparkles className="size-4" aria-hidden /> Demo: bina mic ke try karein
      </p>
      <div className="mb-3 flex flex-wrap gap-2">
        {samples.map((s) => (
          <button key={s} type="button" disabled={disabled} onClick={() => send(s)}
            className="rounded-full bg-white px-3.5 py-1.5 text-lg shadow-sm ring-1 ring-violet-200 transition hover:bg-violet-100 disabled:opacity-50">
            {s}
          </button>
        ))}
      </div>
      <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (text.trim()) send(text) }}>
        <input value={text} onChange={(e) => setText(e.target.value)} disabled={disabled}
          placeholder="Jo bolna hai woh likhiye" className={`${inputClass} min-w-0 flex-1 py-2.5`} />
        <Button kind="secondary" type="submit" icon={MessageSquareText} disabled={disabled || !text.trim()}>Bhejiye</Button>
      </form>
    </div>
  )
}
