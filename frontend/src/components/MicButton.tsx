import { LoaderCircle, Mic, MicOff, Volume2 } from 'lucide-react'
import type { Status } from '../flow/states'

const LABEL: Record<Status, string> = {
  speaking: 'App bol rahi hai… mic band',
  listening: 'Sun rahi hoon… boliye',
  thinking: 'Samajh rahi hoon…',
  waiting: 'Bolne ke liye mic dabaiye',
  finished: '',
}

/** Shows whether the app is speaking or listening (never both). Tap to listen again. */
export function MicButton({ status, onClick, disabled }: { status: Status; onClick: () => void; disabled?: boolean }) {
  const listening = status === 'listening'
  const speaking = status === 'speaking'
  const thinking = status === 'thinking'
  const Icon = disabled ? MicOff : speaking ? Volume2 : thinking ? LoaderCircle : Mic
  return (
    <div className="flex flex-col items-center gap-3">
      <div className="relative flex size-36 items-center justify-center">
        {(listening || speaking) && (
          <>
            <span className={`absolute inset-4 rounded-full animate-ring ${listening ? 'bg-rose-400' : 'bg-sky-400'}`} />
            <span className={`absolute inset-4 rounded-full animate-ring [animation-delay:0.8s] ${listening ? 'bg-rose-400' : 'bg-sky-400'}`} />
          </>
        )}
        <button
          type="button"
          aria-label={LABEL[status] || 'Mic'}
          onClick={onClick}
          disabled={disabled || speaking || thinking || listening}
          className={`relative flex size-28 items-center justify-center rounded-full text-white shadow-xl transition
            ${listening ? 'scale-105 bg-gradient-to-br from-rose-500 to-rose-700 shadow-rose-900/30'
              : speaking ? 'bg-gradient-to-br from-sky-500 to-indigo-600 shadow-sky-900/30'
              : thinking ? 'bg-gradient-to-br from-stone-400 to-stone-500'
              : disabled ? 'bg-stone-300'
              : 'bg-gradient-to-br from-emerald-500 to-emerald-800 shadow-emerald-900/30 hover:scale-105'}
            disabled:cursor-default`}
        >
          <Icon className={`size-12 ${thinking ? 'animate-spin' : ''}`} aria-hidden />
        </button>
      </div>
      <p className="text-lg font-medium text-stone-600">{disabled && status === 'waiting' ? 'Mic band hai: neeche ke button use kijiye' : LABEL[status]}</p>
    </div>
  )
}
