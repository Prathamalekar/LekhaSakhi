import { CircleStop, Mic } from 'lucide-react'
import { Button } from './ui'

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
    <div role="status" className="sticky top-16 z-10 animate-fade-up overflow-hidden rounded-3xl bg-gradient-to-r from-rose-600 to-rose-700 p-4 text-white shadow-lg shadow-rose-900/25">
      <div className="flex items-center gap-3">
        <span className="relative flex size-10 shrink-0 items-center justify-center">
          {state === 'listening' && <span className="absolute inset-0 animate-ring rounded-full bg-white/40" />}
          <span className="relative flex size-10 items-center justify-center rounded-full bg-white/20"><Mic className="size-5" aria-hidden /></span>
        </span>
        <div className="min-w-0 flex-1">
          <p className="font-bold" lang="hi">
            {state === 'error' ? `Recording ruk gayi (${error ?? 'error'})` : state === 'paused' ? 'Recording ruki hai (app bol rahi hai)' : 'बातचीत रिकॉर्ड हो रही है'}
          </p>
          <p className="truncate text-rose-100" lang="hi">
            {interim ? `“${interim}”` : lastSaved ? `Save hua: “${lastSaved}”` : 'Sirf text save hota hai, awaaz nahi.'}
          </p>
          {speaker && <p className="text-sm text-rose-100">Bol rahi hain: <b className="text-white">{speaker}</b> (tile dabakar badlein)</p>}
        </div>
        <Button kind="secondary" icon={CircleStop} className="shrink-0 !text-rose-700" onClick={onStop}>Band</Button>
      </div>
    </div>
  )
}
