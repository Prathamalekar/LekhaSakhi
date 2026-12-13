// The frame of every screen on her phone (section 2 & section 5):
// - Sticky ivory top header with Back (when nested) or Brand emblem, title, online pill, and top-right "Madad".
// - Scrollable main area with generous bottom padding so the fixed bottom bar never hides content.
// - Optional primary action strip above the bottom bar.
// - Fixed BottomBar: Home · Hisaab · [Centre Mic] · Reports · More.
import {
  ArrowLeft,
  BarChart3,
  CircleHelp,
  House,
  LayoutGrid,
  ReceiptText,
  Wifi,
  WifiOff,
  type LucideIcon,
} from 'lucide-react'
import { useEffect, type ReactNode } from 'react'
import type { Line } from '../store/types'
import { askSakhi } from '../voice/sakhiBus'
import type { Speaker } from '../voice/types'
import { BottomBar, type BarTab } from './BottomBar'
import { useMeNav } from './meNav'
import { t as tt } from '../i18n'
import { LanguageSwitch } from './LanguageSwitch'

export interface BigAction {
  label: string
  icon: LucideIcon
  onClick: () => void
  disabled?: boolean
}

export function PhoneFrame({
  title,
  who,
  online,
  speaker,
  help,
  sayOnOpen = true,
  onBack,
  onMic,
  action,
  micLabel = 'Sakhi',
  children,
}: {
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
  micLabel?: string
  children: ReactNode
}) {
  const meNav = useMeNav()

  useEffect(() => {
    if (sayOnOpen) void speaker.speak(help)
    return () => speaker.cancel()
    // Said once, when the screen opens.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const Action = action?.icon

  const tabs: BarTab[] | undefined = meNav
    ? [
        { id: 'khata', label: tt('Home'), icon: House, active: meNav.active === 'khata', onClick: () => meNav.onTab('khata') },
        { id: 'hisaab', label: tt('Hisaab'), icon: ReceiptText, active: meNav.active === 'hisaab', onClick: () => meNav.onTab('hisaab') },
        { id: 'reports', label: tt('Reports'), icon: BarChart3, active: meNav.active === 'reports', onClick: () => meNav.onTab('reports') },
        {
          id: 'more',
          label: tt('More'),
          icon: LayoutGrid,
          active: meNav.active === 'more',
          onClick: () => meNav.onTab('more'),
          badge: meNav.pendingApprovals,
        },
      ]
    : undefined

  return (
    <div className="flex min-h-screen flex-col bg-ivory text-ink">
      <header className="sticky top-0 z-20 border-b border-line bg-ivory/95 backdrop-blur-sm">
        <div className="mx-auto flex max-w-xl items-center gap-2.5 px-4 py-2.5 sm:px-5">
          {onBack ? (
            <button
              type="button"
              onClick={onBack}
              aria-label={tt('Wapas jaaiye')}
              className="flex min-h-12 items-center gap-1 rounded-2xl border border-line bg-surface px-3 text-[0.9375rem] font-semibold text-ink shadow-[var(--shadow-card)] transition hover:bg-sage/40"
            >
              <ArrowLeft className="size-5 shrink-0" aria-hidden />
              <span className="hidden xs:inline sm:inline">{tt('Wapas')}</span>
            </button>
          ) : (
            <span
              aria-hidden
              className="flex size-11 shrink-0 items-center justify-center rounded-2xl bg-primary text-[1.25rem] font-bold text-surface shadow-[var(--shadow-card)]"
            >
              ले
            </span>
          )}

          <div className="min-w-0 flex-1 leading-tight">
            <h1 className="truncate text-[1.25rem] font-semibold text-ink sm:text-[1.375rem]">{tt(title)}</h1>
            <p className="truncate text-[0.875rem] text-ink-soft">{tt(who)}</p>
          </div>

          <div className="flex shrink-0 items-center gap-1.5">
            {online !== null && (
              <span
                className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[0.8125rem] font-semibold ${
                  online ? 'bg-in-soft text-in' : 'bg-turmeric-soft text-ink border border-turmeric/40'
                }`}
              >
                {online ? <Wifi className="size-3.5" aria-hidden /> : <WifiOff className="size-3.5" aria-hidden />}
                <span className="hidden sm:inline">{online ? tt('Online') : tt('Offline')}</span>
              </span>
            )}
            <LanguageSwitch />
            <button
              type="button"
              onClick={() => { speaker.cancel(); void speaker.speak(help) }}
              aria-label={tt('Madad suniye')}
              className="flex min-h-12 items-center gap-1.5 rounded-2xl border border-line bg-surface px-3 text-[0.9375rem] font-semibold text-primary shadow-[var(--shadow-card)] transition hover:bg-sage/45"
            >
              <CircleHelp className="size-5 shrink-0" aria-hidden />
              <span>{tt('Madad')}</span>
            </button>
          </div>
        </div>
      </header>

      <main className={`mx-auto flex w-full max-w-xl flex-1 flex-col gap-4 px-5 py-5 ${action ? 'pb-48' : 'pb-32'}`}>
        {children}
      </main>

      {action && Action && (
        <div className="fixed inset-x-0 bottom-[5.5rem] z-20 pointer-events-none">
          <div className="mx-auto max-w-xl px-5">
            <button
              type="button"
              onClick={action.onClick}
              disabled={action.disabled}
              className="pointer-events-auto flex min-h-[3.5rem] w-full items-center justify-center gap-2.5 rounded-2xl bg-primary px-5 text-[1.0625rem] font-semibold text-surface shadow-lg transition hover:bg-primary-deep active:scale-[0.99] disabled:opacity-50"
            >
              <Action className="size-5 shrink-0" aria-hidden />
              <span>{tt(action.label)}</span>
            </button>
          </div>
        </div>
      )}

      <BottomBar
        tabs={tabs}
        meetingBar={!tabs && onBack ? { back: { label: tt('Wapas'), onClick: onBack } } : undefined}
        onMic={onMic ?? (() => askSakhi(true))}
        micLabel={micLabel}
      />
    </div>
  )
}
