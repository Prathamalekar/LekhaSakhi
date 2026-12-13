// Every spoken line shown large and legible (arm's-length friendly on group phone),
// with Devanagari under Roman Hindi and a clear active speaker badge when speaking.
import { Volume2 } from 'lucide-react'
import type { Line } from '../store/types'
import { i18n, lineText, t as tt } from '../i18n'

export function SpokenLine({ line, speaking }: { line: Line | null; speaking: boolean }) {
  if (!line || (!line.show && !line.speak)) return null
  return (
    <div
      key={line.show}
      aria-live="polite"
      className={`relative animate-fade-up rounded-[1.25rem] border bg-surface p-5 shadow-[var(--shadow-card)] transition duration-150 sm:p-6 ${
        speaking ? 'border-primary ring-2 ring-primary/30' : 'border-line'
      }`}
    >
      <div className="mb-2 flex items-center justify-between gap-2">
        <span
          className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[0.8125rem] font-semibold ${
            speaking ? 'bg-sage text-primary' : 'bg-ivory text-ink-soft'
          }`}
        >
          <Volume2 className={`size-4 ${speaking ? 'animate-pulse text-primary' : 'text-ink-soft'}`} aria-hidden />
          <span>{speaking ? tt('Bol rahi hai…') : tt('Sakhi ne kaha')}</span>
        </span>
      </div>
      <p className="text-[1.5rem] font-semibold leading-snug text-ink sm:text-[1.875rem]">{lineText(line)}</p>
      {i18n.language !== 'hi' && line.speak && line.speak !== line.show && (
        <p lang="hi" className="mt-2.5 text-[1.125rem] leading-relaxed text-ink-soft">{line.speak}</p>
      )}
    </div>
  )
}
