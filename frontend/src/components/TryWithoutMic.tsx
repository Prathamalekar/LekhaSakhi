import { MessageSquareText, Sparkles } from 'lucide-react'
import { useState } from 'react'
import { Button, inputClass } from './ui'
import { t as tt } from '../i18n'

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
    <div className="animate-fade-up rounded-[1.125rem] border border-dashed border-primary/40 bg-sage/45 p-4">
      <p className="mb-3 flex items-center gap-2 text-[0.875rem] font-semibold uppercase tracking-wide text-primary-deep">
        <Sparkles className="size-4" aria-hidden /> {tt('Demo: bina mic ke try karein')}
      </p>
      <div className="mb-3 flex flex-wrap gap-2">
        {samples.map((s) => (
          <button
            key={s}
            type="button"
            disabled={disabled}
            onClick={() => send(s)}
            lang="hi"
            className="min-h-11 rounded-full border border-line bg-surface px-4 py-1.5 text-[1rem] font-medium text-ink shadow-[var(--shadow-card)] transition hover:bg-sage disabled:opacity-50"
          >
            {tt(s)}
          </button>
        ))}
      </div>
      <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (text.trim()) send(text) }}>
        <input
          value={text}
          onChange={(e) => setText(e.target.value)}
          disabled={disabled}
          placeholder={tt('Jo bolna hai woh likhiye')}
          aria-label={tt('Demo vaakya likhiye')}
          className={`${inputClass} min-w-0 flex-1`}
        />
        <Button kind="secondary" type="submit" icon={MessageSquareText} disabled={disabled || !text.trim()}>
          {tt('Bhejiye')}
        </Button>
      </form>
    </div>
  )
}
