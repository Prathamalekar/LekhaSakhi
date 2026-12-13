// Reusable Empty, Loading, and Error states (section 3.4 & section 5).
// Speaks a phrase line ONLY when one from say() is provided — never hard-coded speech.
import { AlertCircle, Inbox, LoaderCircle, RotateCw, Volume2, type LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'
import type { Line } from '../store/types'
import type { Speaker } from '../voice/types'
import { Button, Card } from './ui'
import { t as tt } from '../i18n'

export function EmptyState({ icon: Icon = Inbox, title, message, line, speaker, action }: {
  icon?: LucideIcon
  title: string
  message?: string
  line?: Line
  speaker?: Speaker
  action?: ReactNode
}) {
  return (
    <Card className="flex flex-col items-center gap-3 py-8 text-center animate-fade-up">
      <span className="flex size-14 items-center justify-center rounded-2xl bg-sage text-primary">
        <Icon className="size-7" aria-hidden />
      </span>
      <div className="space-y-1">
        <h3 className="text-[1.125rem] font-semibold text-ink">{tt(title)}</h3>
        {message && <p className="max-w-sm text-[0.9375rem] text-ink-soft">{message}</p>}
      </div>
      <div className="flex flex-wrap items-center justify-center gap-2 pt-1">
        {line && speaker && (
          <Button kind="ghost" icon={Volume2} onClick={() => { speaker.cancel(); void speaker.speak(line) }}>
            {tt('Suniye')}
          </Button>
        )}
        {action}
      </div>
    </Card>
  )
}

export function LoadingState({ label = 'Load ho raha hai…' }: { label?: string }) {
  return (
    <Card className="flex items-center gap-3.5 py-6">
      <LoaderCircle className="size-6 shrink-0 animate-spin text-primary" aria-hidden />
      <p className="text-[1rem] font-medium text-ink-soft">{tt(label)}</p>
    </Card>
  )
}

export function ErrorState({ message, line, speaker, onRetry }: {
  message: string
  line?: Line
  speaker?: Speaker
  onRetry?: () => void
}) {
  return (
    <Card className="space-y-3 border-out/30 bg-out-soft/60 animate-fade-up">
      <div className="flex items-start gap-3 text-out">
        <AlertCircle className="mt-0.5 size-6 shrink-0" aria-hidden />
        <p className="text-[1rem] font-medium leading-snug">{message}</p>
      </div>
      <div className="flex flex-wrap gap-2">
        {onRetry && <Button kind="secondary" icon={RotateCw} onClick={onRetry}>{tt('Dobara koshish kijiye')}</Button>}
        {line && speaker && (
          <Button kind="ghost" icon={Volume2} onClick={() => { speaker.cancel(); void speaker.speak(line) }}>
            {tt('Suniye')}
          </Button>
        )}
      </div>
    </Card>
  )
}
