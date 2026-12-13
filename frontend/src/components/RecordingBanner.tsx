import { CircleStop, Mic } from 'lucide-react'
import { Button } from './ui'
import { t as tt } from '../i18n'

/** Stays visible whenever discussion is being recorded, so everyone knows. */
export function RecordingBanner({ state, interim, lastSaved, speaker, error, onStop }: {
  state: 'listening' | 'paused' | 'error'
  interim: string
  lastSaved: string | null
  speaker: string | null
  error?: string | null
  onStop: () => void
}) {
  return (
    <div
      role="status"
      className="sticky top-16 z-10 animate-fade-up rounded-[1.125rem] border border-out bg-out p-4 text-surface shadow-[var(--shadow-card)]"
    >
      <div className="flex items-center gap-3">
        <span className="relative flex size-11 shrink-0 items-center justify-center">
          {state === 'listening' && <span aria-hidden className="absolute inset-0 animate-ring rounded-full bg-surface/40" />}
          <span className="relative flex size-10 items-center justify-center rounded-full bg-surface/20">
            <Mic className="size-5" aria-hidden />
          </span>
        </span>
        <div className="min-w-0 flex-1">
          <p className="font-semibold" lang="hi">
            {state === 'error'
              ? tt('Recording ruk gayi ({0})', error ?? 'error')
              : state === 'paused'
                ? tt('Recording ruki hai (app bol rahi hai)')
                : 'बातचीत रिकॉर्ड हो रही है'}
          </p>
          <p className="truncate text-[0.9375rem] text-surface/90" lang="hi">
            {interim ? `“${interim}”` : lastSaved ? tt('Save hua: “{0}”', lastSaved) : tt('Sirf text save hota hai, awaaz nahi.')}
          </p>
          {speaker && (
            <p className="text-[0.875rem] text-surface/90">
              {tt('Bol rahi hain:')} <b className="text-surface">{speaker}</b> {tt('(tile dabakar badlein)')}
            </p>
          )}
        </div>
        <Button kind="secondary" icon={CircleStop} className="shrink-0 text-out" onClick={onStop}>
          {tt('Band')}
        </Button>
      </div>
    </div>
  )
}
