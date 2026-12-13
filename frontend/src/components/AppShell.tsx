// Frame for Group Phone and Console screens (section 2):
// - Wide screens (>= 768px) with navigation: fixed left sidebar + centre mic centred at bottom of content.
// - Small screens (< 768px) with navigation: fixed BottomBar with side tabs + raised centre mic.
// - During meetings (meetingBar or no onNav): side tabs disappear; BottomBar shows Back · [Centre Mic] · Next.
// - Help ("Madad") always reachable in top right of the header.
import { ArrowLeft, BookOpen, CircleHelp, House, Settings, Users, type LucideIcon } from 'lucide-react'
import { useContext, type ReactNode } from 'react'
import type { Line } from '../store/types'
import { askSakhi } from '../voice/sakhiBus'
import type { Speaker } from '../voice/types'
import { BottomBar, type BarTab, type MeetingBarActions } from './BottomBar'
import { BackToMine, NavTargets, type NavTarget } from './navTargets'
import { t as tt } from '../i18n'
import { LanguageSwitch } from './LanguageSwitch'

export type { NavTarget }

const NAV: Array<[NavTarget, string, LucideIcon]> = [
  ['home', 'Home', House],
  ['members', 'Sadasya', Users],
  ['ledger', 'Ledger', BookOpen],
  ['settings', 'Settings', Settings],
]

/** The frame around Group Phone, Console, and Shared screens. */
export function AppShell({
  groupName,
  active,
  onNav,
  children,
  wide = false,
  meetingBar,
  onMic,
  micLabel = 'Sakhi',
  micDisabled = false,
  help,
  speaker,
}: {
  groupName?: string
  active?: NavTarget
  onNav?: (target: NavTarget) => void
  children: ReactNode
  wide?: boolean
  meetingBar?: MeetingBarActions
  onMic?: () => void
  micLabel?: string
  micDisabled?: boolean
  help?: Line
  speaker?: Speaker
}) {
  const allowed = useContext(NavTargets)
  const backToMine = useContext(BackToMine)
  const nav = NAV.filter(([target]) => allowed.includes(target))
  const showSidebar = Boolean(onNav && nav.length > 0 && !meetingBar)

  const tabs: BarTab[] | undefined =
    onNav && nav.length > 0 && !meetingBar
      ? nav.map(([target, label, Icon]) => ({
          id: target,
          label: tt(label),
          icon: Icon,
          active: active === target,
          onClick: () => onNav(target),
        }))
      : undefined

  function handleHelp() {
    if (help && speaker) {
      speaker.cancel()
      void speaker.speak(help)
    } else {
      askSakhi(false)
    }
  }

  return (
    <div className="min-h-screen bg-ivory text-ink">
      {/* Desktop left sidebar for Console / Group navigation (>= 768px) */}
      {showSidebar && (
        <aside
          aria-label={tt('Console navigation')}
          className="hidden md:fixed md:inset-y-0 md:left-0 md:z-30 md:flex md:w-64 md:flex-col md:border-r md:border-line md:bg-surface"
        >
          <div className="flex items-center gap-3 border-b border-line px-5 py-4">
            <span
              aria-hidden
              className="flex size-11 shrink-0 items-center justify-center rounded-2xl bg-primary text-[1.25rem] font-bold text-surface shadow-[var(--shadow-card)]"
            >
              ले
            </span>
            <div className="min-w-0 flex-1 leading-tight">
              <p className="truncate text-[1.125rem] font-bold text-ink">{tt('Lekha Sakhi')}</p>
              <p className="truncate text-[0.875rem] text-ink-soft">{groupName ?? tt('Samooh ka hisaab')}</p>
            </div>
          </div>

          <nav className="flex-1 space-y-1.5 p-3">
            {nav.map(([target, label, Icon]) => {
              const isCurrent = active === target
              return (
                <button
                  key={target}
                  type="button"
                  onClick={() => onNav?.(target)}
                  aria-current={isCurrent ? 'page' : undefined}
                  className={`flex min-h-12 w-full items-center gap-3 rounded-2xl px-3.5 py-2.5 text-[1rem] font-semibold transition duration-150 ${
                    isCurrent
                      ? 'bg-sage text-primary'
                      : 'text-ink-soft hover:bg-ivory hover:text-ink'
                  }`}
                >
                  <Icon className="size-5 shrink-0" aria-hidden />
                  <span className="truncate">{tt(label)}</span>
                </button>
              )
            })}
          </nav>

          <div className="border-t border-line px-4 py-3.5 text-[0.875rem] text-ink-soft">
            <p className="font-semibold text-ink">{tt('Bharose ka hisaab')}</p>
            <p className="mt-0.5 leading-snug">{tt('Kuch bhi "haan" ke bina darj nahi hota.')}</p>
          </div>
        </aside>
      )}

      <div className={showSidebar ? 'md:pl-64' : ''}>
        <header className="sticky top-0 z-20 border-b border-line bg-ivory/95 backdrop-blur-sm">
          <div className={`mx-auto flex items-center gap-3 px-4 py-2.5 sm:px-6 ${wide ? 'max-w-6xl' : 'max-w-4xl'}`}>
            {backToMine ? (
              <button type="button" onClick={backToMine} aria-label={tt('Mera khata')}
                className="flex min-h-11 shrink-0 items-center gap-1 rounded-2xl bg-primary px-2.5 text-[0.875rem] font-semibold text-surface shadow-[var(--shadow-card)] hover:bg-primary-deep">
                <ArrowLeft className="size-4" aria-hidden />
                <span>{tt('Mera khata')}</span>
              </button>
            ) : (
              <span
                aria-hidden
                className={`flex size-11 shrink-0 items-center justify-center rounded-2xl bg-primary text-[1.25rem] font-bold text-surface shadow-[var(--shadow-card)] ${
                  showSidebar ? 'md:hidden' : ''
                }`}
              >
                ले
              </span>
            )}
            <div className="min-w-0 flex-1 leading-tight">
              {backToMine ? (                 // little room beside the back button: the group's name alone
                <p className="line-clamp-2 text-[1rem] font-bold text-ink">{groupName ?? tt('Samooh ka hisaab')}</p>
              ) : (
                <>
                  <p className={`truncate text-[1.125rem] font-bold text-ink ${showSidebar ? 'md:hidden' : ''}`}>
                    {tt('Lekha Sakhi')}
                  </p>
                  <p className="truncate text-[0.875rem] text-ink-soft md:text-[1rem] md:font-semibold md:text-ink">
                    {groupName ?? tt('Samooh ka hisaab')}
                  </p>
                </>
              )}
            </div>
            <LanguageSwitch />
            <button
              type="button"
              onClick={handleHelp}
              aria-label={tt('Madad')}
              className="flex min-h-12 shrink-0 items-center gap-1.5 rounded-2xl border border-line bg-surface px-3.5 text-[0.9375rem] font-semibold text-primary shadow-[var(--shadow-card)] transition hover:bg-sage/45"
            >
              <CircleHelp className="size-5 shrink-0" aria-hidden />
              <span className={backToMine ? 'hidden sm:inline' : ''}>{tt('Madad')}</span>
            </button>
          </div>
        </header>

        <main className={`mx-auto flex flex-col gap-5 px-5 py-5 pb-32 sm:px-6 ${wide ? 'max-w-6xl' : 'max-w-4xl'}`}>
          {children}
        </main>
      </div>

      <BottomBar
        tabs={tabs}
        meetingBar={meetingBar}
        onMic={onMic}
        micLabel={micLabel}
        micDisabled={micDisabled}
        desktopOffset={showSidebar}
        mobileOnlyTabs={showSidebar}
      />
    </div>
  )
}

export function PageTitle({ title, subtitle, actions }: { title: string; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3 animate-fade-up">
      <div className="min-w-0 flex-1">
        <h1 className="text-[1.5rem] font-semibold leading-tight tracking-tight text-ink sm:text-[1.75rem]">{tt(title)}</h1>
        {subtitle && <p className="mt-1 text-[1rem] text-ink-soft">{typeof subtitle === 'string' ? tt(subtitle) : subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  )
}
