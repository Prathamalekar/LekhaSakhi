import type { Status } from '../flow/states'

const LABEL: Record<Status, string> = {
  speaking: 'App bol rahi hai…',
  listening: 'Sun rahi hoon… boliye',
  thinking: 'Samajh rahi hoon…',
  waiting: 'Mic dabaiye',
  finished: '',
}

/** Shows whether the app is speaking or listening (never both). Tap to listen again. */
export function MicButton({ status, onClick, disabled }: { status: Status; onClick: () => void; disabled?: boolean }) {
  const listening = status === 'listening'
  const busy = status === 'speaking' || status === 'thinking'
  return (
    <div className="flex flex-col items-center gap-2">
      <button
        type="button"
        aria-label="Mic"
        onClick={onClick}
        disabled={disabled || busy || listening}
        className={`flex h-28 w-28 items-center justify-center rounded-full text-5xl shadow-lg transition
          ${listening ? 'animate-pulse bg-rose-600 text-white' : busy ? 'bg-stone-300' : 'bg-emerald-700 text-white hover:bg-emerald-800'}
          disabled:cursor-default`}
      >
        {status === 'speaking' ? '🔊' : status === 'thinking' ? '⏳' : '🎤'}
      </button>
      <p className="text-lg text-stone-600">{disabled && status === 'waiting' ? 'Mic band hai' : LABEL[status]}</p>
    </div>
  )
}
