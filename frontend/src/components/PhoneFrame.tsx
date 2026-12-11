// The frame of every screen on her phone (section 11): a status strip at the top, the screen, one
// big action, and a fixed bottom row (mic, help, back) that never moves. Touch targets are at
// least 56 px, text at least 18 px.
import { ArrowLeft, CircleHelp, Mic, Wifi, WifiOff, type LucideIcon } from 'lucide-react'
import { useEffect, type ReactNode } from 'react'
import type { Line } from '../store/types'
import { askSakhi } from '../voice/sakhiBus'
import type { Speaker } from '../voice/types'

export interface BigAction {
  label: string
  icon: LucideIcon
  onClick: () => void
  disabled?: boolean
}

export function PhoneFrame({ title, who, online, speaker, help, sayOnOpen = true, onBack, onMic, action, children }: {
  title: string
  /** Whose phone: her name. */
  who: string
  online: boolean | null
  speaker: Speaker
  /** What the help button says, and what the screen says when it opens. */
  help: Line
  sayOnOpen?: boolean
  onBack?: () => void
  /** The mic: by default it opens Sakhi, listening (voice/sakhiBus). */
  onMic?: () => void
  action?: BigAction
  children: ReactNode
}) {
  useEffect(() => {
    if (sayOnOpen) void speaker.speak(help)
    return () => speaker.cancel()
    // Said once, when the screen opens.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const Action = action?.icon
  return (
    <div className="flex min-h-screen flex-col bg-[#fbf7ef] text-lg">
      <header className="sticky top-0 z-20 flex items-center gap-3 border-b border-stone-200 bg-[#fbf7ef]/95 px-4 py-3 backdrop-blur">
        <span className="flex size-10 items-center justify-center rounded-2xl bg-emerald-700 text-xl font-black text-white">ले</span>
        <div className="min-w-0 flex-1 leading-tight">
          <h1 className="truncate text-xl font-bold text-stone-900">{title}</h1>
          <p className="truncate text-base text-stone-500">{who}</p>
        </div>
        {online !== null && (
          <span className={`flex items-center gap-1 rounded-full px-3 py-1 text-base ${online ? 'bg-emerald-50 text-emerald-800' : 'bg-amber-50 text-amber-900'}`}>
            {online ? <Wifi className="size-4" aria-hidden /> : <WifiOff className="size-4" aria-hidden />}
            {online ? 'Online' : 'Offline'}
          </span>
        )}
      </header>

      <main className="mx-auto flex w-full max-w-xl flex-1 flex-col gap-4 px-4 py-5 pb-48">{children}</main>

      <div className="fixed inset-x-0 bottom-0 z-20 border-t border-stone-200 bg-white/95 backdrop-blur">
        {action && Action && (
          <div className="mx-auto max-w-xl px-4 pt-3">
            <button type="button" onClick={action.onClick} disabled={action.disabled}
              className="flex min-h-16 w-full items-center justify-center gap-3 rounded-2xl bg-emerald-700 px-5 text-xl font-bold text-white shadow-md disabled:opacity-50">
              <Action className="size-7" aria-hidden /> {action.label}
            </button>
          </div>
        )}
        <nav className="mx-auto grid max-w-xl grid-cols-3">
          <button type="button" onClick={onMic ?? (() => askSakhi(true))} aria-label="Boliye"
            className="flex min-h-16 flex-col items-center justify-center gap-0.5 text-base text-stone-700 disabled:text-stone-300">
            <Mic className="size-7" aria-hidden /> Boliye
          </button>
          <button type="button" onClick={() => { speaker.cancel(); void speaker.speak(help) }} aria-label="Madad"
            className="flex min-h-16 flex-col items-center justify-center gap-0.5 text-base text-stone-700">
            <CircleHelp className="size-7" aria-hidden /> Madad
          </button>
          <button type="button" onClick={onBack} disabled={!onBack} aria-label="Wapas"
            className="flex min-h-16 flex-col items-center justify-center gap-0.5 text-base text-stone-700 disabled:text-stone-300">
            <ArrowLeft className="size-7" aria-hidden /> Wapas
          </button>
        </nav>
      </div>
    </div>
  )
}
