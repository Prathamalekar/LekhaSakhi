// Single fixed bottom bar with the ONE raised centre mic across every screen and mode (section 2).
import {
  ArrowLeft,
  ArrowRight,
  LoaderCircle,
  Mic,
  MicOff,
  Volume2,
  type LucideIcon,
} from 'lucide-react'
import { useSakhiUi } from '../design/sakhiUi'
import { useAssistant } from '../voice/assistantStore'
import { askSakhi } from '../voice/sakhiBus'
import { Waveform } from './Waveform'
import { t as tt } from '../i18n'

export interface BarTab {
  id: string
  label: string
  icon: LucideIcon
  active: boolean
  onClick: () => void
  badge?: number
}

export interface MeetingBarActions {
  back?: { label?: string; onClick: () => void; disabled?: boolean }
  next?: { label: string; onClick: () => void; disabled?: boolean; icon?: LucideIcon }
}

/** The centre mic button, shared between mobile bottom bar and desktop console bottom bar. */
export function CentreMicButton({
  onMic,
  label = 'Sakhi',
  disabled = false,
}: {
  onMic?: () => void
  label?: string
  disabled?: boolean
}) {
  const ui = useSakhiUi()
  const env = useAssistant()
  const busyElsewhere = env.micBusy || ui.localMicBusy > 0
  const listening = ui.status === 'listening'
  const thinking = ui.status === 'thinking'
  const speaking = ui.status === 'speaking'
  const isDisabled = disabled || (busyElsewhere && !listening) || thinking || speaking

  const ariaLabel = listening
    ? 'Sun rahi hai, rokne ke liye dabaiye'
    : thinking
      ? 'Samajh rahi hoon'
      : speaking
        ? 'Sakhi bol rahi hai'
        : busyElsewhere
          ? 'Mic abhi doosre kaam mein hai'
          : tt('{0} se boliye', label)

  function handleTap() {
    if (listening && ui.stop) {
      ui.stop()
      return
    }
    if (onMic) onMic()
    else askSakhi(true)
  }

  return (
    <div className="flex flex-col items-center">
      <div className="relative -mt-5 flex items-center justify-center">
        {listening && (
          <>
            <span aria-hidden className="pointer-events-none absolute -inset-1.5 rounded-full bg-turmeric/45 animate-ring" />
            <span aria-hidden className="pointer-events-none absolute -inset-1.5 rounded-full bg-turmeric/30 animate-ring [animation-delay:0.75s]" />
          </>
        )}
        <button
          type="button"
          onClick={handleTap}
          disabled={isDisabled}
          aria-label={tt(ariaLabel)}
          className={`relative flex size-[68px] items-center justify-center rounded-full ring-4 shadow-[var(--shadow-mic)] transition duration-150 ease-out active:scale-95
            ${listening
              ? 'bg-primary text-surface ring-turmeric'
              : busyElsewhere
                ? 'bg-sage text-ink-soft ring-ivory shadow-none'
                : thinking || speaking
                  ? 'bg-primary-deep text-surface ring-ivory'
                  : 'bg-primary text-surface ring-ivory hover:bg-primary-deep'
            }
            disabled:cursor-not-allowed`}
        >
          {listening ? (
            <Waveform active size="sm" tone="light" />
          ) : thinking ? (
            <LoaderCircle className="size-7 animate-spin" aria-hidden />
          ) : speaking ? (
            <Volume2 className="size-7" aria-hidden />
          ) : busyElsewhere ? (
            <MicOff className="size-7" aria-hidden />
          ) : (
            <Mic className="size-7" aria-hidden />
          )}

          {ui.offline && (
            <span
              title={tt('Offline — phone khud samjhega')}
              aria-hidden
              className="absolute right-0.5 top-0.5 size-3.5 rounded-full bg-turmeric ring-2 ring-ivory"
            />
          )}
        </button>
      </div>
      <span className="mt-1 max-w-[5.25rem] truncate text-[0.75rem] font-semibold leading-tight text-ink">
        {tt(listening ? 'Sun rahi…' : thinking ? 'Soch rahi…' : speaking ? 'Bol rahi…' : label)}
      </span>
    </div>
  )
}

function TabItem({ tab }: { tab: BarTab }) {
  const Icon = tab.icon
  return (
    <button
      type="button"
      onClick={tab.onClick}
      aria-current={tab.active ? 'page' : undefined}
      className={`flex min-h-[3.5rem] min-w-0 flex-col items-center justify-center gap-0.5 px-1 py-1.5 transition duration-150 ${
        tab.active ? 'text-primary' : 'text-ink-soft hover:text-ink'
      }`}
    >
      <span
        className={`relative flex h-8 w-12 items-center justify-center rounded-full transition duration-150 ${
          tab.active ? 'bg-sage text-primary' : 'bg-transparent'
        }`}
      >
        <Icon className="size-5" aria-hidden />
        {tab.badge && tab.badge > 0 ? (
          <span className="absolute -right-0.5 -top-0.5 flex min-w-4 items-center justify-center rounded-full bg-turmeric px-1 text-[0.6875rem] font-bold leading-4 text-ink">
            {tab.badge}
          </span>
        ) : null}
      </span>
      <span className="max-w-full truncate text-[0.75rem] font-semibold leading-tight">
        {tt(tab.label)}
      </span>
    </button>
  )
}

export function BottomBar({
  tabs,
  meetingBar,
  onMic,
  micLabel = 'Sakhi',
  micDisabled = false,
  desktopOffset = false,
  mobileOnlyTabs = false,
}: {
  tabs?: BarTab[]
  meetingBar?: MeetingBarActions
  onMic?: () => void
  micLabel?: string
  micDisabled?: boolean
  desktopOffset?: boolean
  mobileOnlyTabs?: boolean
}) {
  const list = tabs ?? []
  const half = Math.ceil(list.length / 2)
  const leftTabs = list.slice(0, half)
  const rightTabs = list.slice(half)
  const NextIcon = meetingBar?.next?.icon ?? ArrowRight

  return (
    <div
      className={`fixed inset-x-0 bottom-0 z-30 border-t border-line bg-surface/95 pb-[env(safe-area-inset-bottom)] backdrop-blur-sm ${
        desktopOffset ? 'md:left-64' : ''
      }`}
    >
      {meetingBar ? (
        <nav aria-label={tt('Baithak navigation')} className="mx-auto grid max-w-2xl grid-cols-[1fr_auto_1fr] items-end gap-2 px-3 pb-2 pt-1">
          <div className="flex justify-start">
            {meetingBar.back ? (
              <button
                type="button"
                onClick={meetingBar.back.onClick}
                disabled={meetingBar.back.disabled}
                className="flex min-h-[3.25rem] items-center gap-1.5 rounded-2xl px-3 py-2 text-[0.9375rem] font-semibold text-ink-soft transition hover:bg-sage/50 hover:text-ink disabled:opacity-40"
              >
                <ArrowLeft className="size-5 shrink-0" aria-hidden />
                <span className="truncate">{meetingBar.back.label ?? tt('Wapas')}</span>
              </button>
            ) : <span />}
          </div>
          <CentreMicButton onMic={onMic} label={tt(micLabel)} disabled={micDisabled} />
          <div className="flex justify-end">
            {meetingBar.next ? (
              <button
                type="button"
                onClick={meetingBar.next.onClick}
                disabled={meetingBar.next.disabled}
                className="flex min-h-[3.25rem] items-center gap-1.5 rounded-2xl bg-primary px-3.5 py-2 text-[0.9375rem] font-semibold text-surface shadow-[var(--shadow-card)] transition hover:bg-primary-deep disabled:opacity-40"
              >
                <span className="truncate">{tt(meetingBar.next.label)}</span>
                <NextIcon className="size-5 shrink-0" aria-hidden />
              </button>
            ) : <span />}
          </div>
        </nav>
      ) : list.length > 0 ? (
        <>
          <nav
            aria-label={tt('Mukhya navigation')}
            className={`mx-auto grid max-w-xl items-end px-1.5 pb-1.5 pt-1 ${
              mobileOnlyTabs ? 'md:hidden' : ''
            } ${list.length === 4 ? 'grid-cols-[1fr_1fr_auto_1fr_1fr]' : 'grid-cols-[1fr_auto_1fr]'}`}
          >
            {leftTabs.map((t) => <TabItem key={t.id} tab={t} />)}
            <div className="px-1.5">
              <CentreMicButton onMic={onMic} label={tt(micLabel)} disabled={micDisabled} />
            </div>
            {rightTabs.map((t) => <TabItem key={t.id} tab={t} />)}
          </nav>

          {mobileOnlyTabs && (
            <div className="hidden justify-center pb-2 pt-1 md:flex">
              <CentreMicButton onMic={onMic} label={tt(micLabel)} disabled={micDisabled} />
            </div>
          )}
        </>
      ) : (
        <div className="flex justify-center pb-2 pt-1">
          <CentreMicButton onMic={onMic} label={tt(micLabel)} disabled={micDisabled} />
        </div>
      )}
    </div>
  )
}
