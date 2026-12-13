// Task-level microphone button (Turn, Cash Count, Notes read-back) styled to section 6 voice states:
// idle/waiting (teal), listening (turmeric pulsing ring + waveform), thinking (spinner),
// speaking (speaker icon, mic disabled), disabled/no-mic (clear message).
import { CircleStop, LoaderCircle, Mic, MicOff, Volume2 } from 'lucide-react'
import type { Status } from '../flow/states'
import { Waveform } from './Waveform'
import { t as tt } from '../i18n'

const LABEL: Record<Status, string> = {
  speaking: 'App bol rahi hai… mic band',
  listening: 'Sun rahi hoon… boliye',
  thinking: 'Samajh rahi hoon…',
  waiting: 'Boliye: mic dabakar rakam bataiye',
  finished: '',
}

/** Shows whether the app is speaking or listening (never both). Tap to listen again. */
export function MicButton({ status, onClick, disabled, prompt, onStop }: {
  status: Status
  onClick: () => void
  disabled?: boolean
  prompt?: string
  onStop?: () => void
}) {
  const listening = status === 'listening'
  const speaking = status === 'speaking'
  const thinking = status === 'thinking'
  const Icon = disabled ? MicOff : speaking ? Volume2 : thinking ? LoaderCircle : Mic

  const ariaLabel = listening
    ? 'Sun rahi hai, boliye'
    : thinking
      ? 'Samajh rahi hoon'
      : speaking
        ? 'App bol rahi hai'
        : disabled
          ? 'Mic band hai'
          : prompt ?? LABEL[status] ?? 'Mic'

  return (
    <div className="flex flex-col items-center gap-3.5 py-2">
      <div className="relative flex size-36 items-center justify-center">
        {listening && (
          <>
            <span aria-hidden className="absolute inset-2 rounded-full bg-turmeric/45 animate-ring" />
            <span aria-hidden className="absolute inset-2 rounded-full bg-turmeric/25 animate-ring [animation-delay:0.75s]" />
          </>
        )}
        {speaking && (
          <span aria-hidden className="absolute inset-3 rounded-full bg-sage animate-ring" />
        )}
        <button
          type="button"
          aria-label={tt(ariaLabel)}
          onClick={onClick}
          disabled={disabled || speaking || thinking || listening}
          className={`relative flex size-28 items-center justify-center rounded-full shadow-[var(--shadow-mic)] transition duration-150 ease-out
            ${listening
              ? 'scale-105 bg-primary text-surface ring-4 ring-turmeric'
              : speaking
                ? 'bg-primary-deep text-surface ring-4 ring-sage'
                : thinking
                  ? 'bg-primary-deep text-surface'
                  : disabled
                    ? 'bg-sage text-ink-soft shadow-none'
                    : 'bg-primary text-surface hover:bg-primary-deep hover:scale-[1.03]'
            }
            disabled:cursor-default`}
        >
          <Icon className={`size-12 ${thinking ? 'animate-spin' : ''}`} aria-hidden />
        </button>
      </div>

      {listening && <Waveform active size="lg" tone="primary" />}

      <p className="max-w-sm text-center text-[1.0625rem] font-semibold text-ink">
        {disabled && status === 'waiting'
          ? tt('Mic ki ijaazat nahi mili: neeche keypad ya button use kijiye')
          : status === 'waiting' && prompt
            ? prompt
            : LABEL[status]}
      </p>

      {listening && onStop && (
        <button
          type="button"
          onClick={onStop}
          className="inline-flex min-h-12 items-center gap-2 rounded-2xl bg-out px-5 py-2.5 text-[1rem] font-semibold text-surface shadow-[var(--shadow-card)] hover:brightness-95"
        >
          <CircleStop className="size-5" aria-hidden />
          <span>{tt('Rokiye')}</span>
        </button>
      )}
    </div>
  )
}
