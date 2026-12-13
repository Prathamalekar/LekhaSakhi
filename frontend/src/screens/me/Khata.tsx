// Her khata (section 5 & section 11.2): greeting, savings by type, her loan & next instalment
// (tap any number to hear it aloud), "Bolkar puchhiye" card, recent diary entries, and quick actions.
import {
  IndianRupee,
  ArrowRight,
  BookOpen,
  CalendarClock,
  CircleCheck,
  HandCoins,
  Landmark,
  Mic,
  Network,
  PhoneCall,
  PiggyBank,
  QrCode,
  Settings2,
  ShieldCheck,
  UsersRound,
  Volume2,
  Wallet,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import { Avatar } from '../../components/Avatar'
import { EntryRow } from '../../components/EntryRow'
import { PhoneFrame } from '../../components/PhoneFrame'
import { ErrorState, LoadingState } from '../../components/States'
import { SummaryCard } from '../../components/SummaryCard'
import { SyncBadge } from '../../components/SyncBadge'
import { Card, ErrorNote, rupees } from '../../components/ui'
import { khataFigures, nextInstalment } from '../../flow/myBooks'
import * as approvals from '../../store/approvals'
import * as diary from '../../store/livelihoods'
import * as mine from '../../store/me'
import { canScanQr } from '../../store/offlineApproval'
import * as reports from '../../store/reports'
import type { IncomeEntry, Involved, Me, Position } from '../../store/types'
import { shown } from '../../store/types'
import { dateLine, say, toWords } from '../../voice/readback'
import { askSakhi } from '../../voice/sakhiBus'
import type { Speaker } from '../../voice/types'
import { t as tt } from '../../i18n'

export type MeScreen =
  | 'khata'
  | 'hisaab'
  | 'reports'
  | 'more'
  | 'loan'
  | 'goals'
  | 'schemes'
  | 'income'
  | 'settings'
  | 'approvals'
  | 'scan'
  | 'privacy'
  | 'federation'
  | 'learn'
  | 'whats_new'
  | 'messages'
  | 'disputes'
  | 'pay'

export function Khata({ me, speaker, onGo, onManage, onPendingCount }: {
  me: Me
  speaker: Speaker
  onGo: (to: MeScreen) => void
  onManage?: () => void
  onPendingCount?: (count: number) => void
}) {
  const [position, setPosition] = useState<Position | null>(null)
  const [stale, setStale] = useState(false)
  const [loading, setLoading] = useState(Boolean(me.member_id))
  const [nextDue, setNextDue] = useState<ReturnType<typeof nextInstalment>>(null)
  const [recentDiary, setRecentDiary] = useState<IncomeEntry[]>([])
  const [asked, setAsked] = useState<Involved[]>([])
  const [error, setError] = useState<string | null>(null)
  const [reloadKey, setReloadKey] = useState(0)

  useEffect(() => {
    let alive = true
    if (me.member_id) {
      mine.khata(me.member_id).then(
        (k) => {
          if (alive) {
            setPosition(k.value)
            setStale(k.stale)
            setLoading(false)
          }
        },
        (err) => {
          if (alive) {
            setError(shown(err))
            setStale(true)
            setLoading(false)
          }
        },
      )
      mine.loans(me.member_id).then(
        (k) => {
          if (!alive) return
          const active = k.value.find((l) => l.loan.status === 'active')
          setNextDue(active ? nextInstalment(active.loan) : null)
        },
        () => {
          if (alive) setNextDue(null)
        },
      )
      diary.income(me.member_id).then(
        (inc) => {
          if (alive) setRecentDiary(inc.recent.slice(0, 3))
        },
        () => {
          if (alive) setRecentDiary([])
        },
      )
    }
    approvals.mine().then(
      (list) => {
        if (!alive) return
        setAsked(list)
        const count = list.filter(
          (a) => a.as === 'signer' || (a.as === 'member' && a.proposal.needs_consent && !a.proposal.consented),
        ).length
        onPendingCount?.(count)
      },
      () => {
        if (alive) {
          setAsked([])
          onPendingCount?.(0)
        }
      },
    )
    return () => { alive = false }
  }, [me.member_id, reloadKey, onPendingCount])

  async function sayTotal(kind: 'savings' | 'loan') {
    if (!me.member_id) return
    speaker.cancel()
    try {
      void speaker.speak((await mine.sayBalance(me.member_id, kind)).line)
    } catch (err) {
      setError(shown(err))
    }
  }

  const [calling, setCalling] = useState(false)

  /** Her phone rings with her balance: for when reading the screen is hard. */
  async function callMe() {
    if (!me.member_id) return
    setCalling(true)
    setError(null)
    try {
      void speaker.speak((await mine.callMe(me.member_id)).line)
    } catch (err) {
      setError(shown(err))
    } finally {
      setCalling(false)
    }
  }

  const [reading, setReading] = useState(false)

  /** Her passbook: the summary said aloud, then the PDF in the phone's viewer. */
  async function openPassbook() {
    if (!me.member_id) return
    setReading(true)
    setError(null)
    speaker.cancel()
    try {
      void speaker.speak((await reports.passbook(me.member_id)).line)
      await reports.keepFile(await reports.passbookPdf(me.member_id), 'passbook.pdf')
    } catch (err) {
      setError(shown(err))
    } finally {
      setReading(false)
    }
  }

  const toSign = asked.filter((a) => a.as === 'signer' || (a.as === 'member' && a.proposal.needs_consent && !a.proposal.consented))
  const action = toSign.length
    ? { label: tt('Manzoori dijiye ({0})', toSign.length), icon: CircleCheck, onClick: () => onGo('approvals') }
    : canScanQr() ? { label: tt('QR se manzoori'), icon: QrCode, onClick: () => onGo('scan') } : undefined

  const figures = position ? khataFigures(position) : []

  return (
    <PhoneFrame
      title={tt('Mera khata')}
      who={me.name}
      online={position ? !stale : null}
      speaker={speaker}
      help={say('me_help_khata')}
      action={action}
      onMic={() => askSakhi(true)}
    >
      {/* Greeting row */}
      <div className="flex items-center justify-between gap-3 animate-fade-up">
        <div className="min-w-0 flex-1">
          <h2 className="truncate text-[1.5rem] font-semibold leading-tight text-ink">
            {tt('Namaste,')} {me.name}!
          </h2>
          <p className="mt-0.5 text-[0.9375rem] text-ink-soft">
            {me.member_id ? tt('Kisi bhi rakam ko chhookar suniye — yeh sirf aapka khata hai.')
              : tt('Aap samooh ka kaam sambhalti hain. Meeting, sadasya aur bahi “Samooh sambhaliye” mein hain.')}
          </p>
        </div>
        <Avatar name={me.name} size="md" />
      </div>

      {/* Honest offline banner */}
      {stale && position && (
        <div role="status" className="flex flex-wrap items-center gap-2.5 rounded-2xl border border-turmeric/50 bg-turmeric-soft px-4 py-3 text-[0.9375rem] text-ink">
          <SyncBadge state="stale" />
          <span className="flex-1">{say('me_offline').show}</span>
        </div>
      )}

      {/* Loading / error states */}
      {loading && <LoadingState label={tt('Aapka khata load ho raha hai…')} />}
      {!loading && error && !position && (
        <ErrorState
          message={error}
          onRetry={() => { setError(null); setLoading(true); setReloadKey((k) => k + 1) }}
        />
      )}

      {/* Summary card: savings by type, loan left, next instalment */}
      {position && (
        <SummaryCard
          title={tt('Kul bachat')}
          period={stale ? 'Aakhri sync' : 'Aaj tak'}
          mainAmount={position.savings_total}
          mainSubtitle="Rakam sunne ke liye chhuiye"
          mainAriaLabel={`कुल बचत ${toWords(position.savings_total)} रुपये`}
          onSpeakMain={() => void sayTotal('savings')}
          metrics={[
            {
              label: tt('Kul bachat'),
              amount: position.savings_total,
              direction: 'in',
              wordLabel: 'Jama',
              ariaLabel: `कुल बचत ${toWords(position.savings_total)} रुपये`,
              onSpeak: () => void sayTotal('savings'),
            },
            {
              label: tt('Baaki loan'),
              amount: position.loan,
              direction: position.loan > 0 ? 'out' : 'neutral',
              wordLabel: position.loan > 0 ? 'Baaki' : 'Koi loan nahi',
              ariaLabel: `बाकी लोन ${toWords(position.loan)} रुपये`,
              onSpeak: () => void sayTotal('loan'),
            },
          ]}
          footer={
            <div className="space-y-3 border-t border-line pt-3">
              {figures.length > 0 && (
                <ul className="divide-y divide-line">
                  {figures.map((f) => (
                    <li key={f.key}>
                      <button
                        type="button"
                        aria-label={f.line.speak}
                        onClick={() => { speaker.cancel(); void speaker.speak(f.line) }}
                        className="flex min-h-12 w-full items-center justify-between gap-3 py-2 text-left transition hover:text-primary"
                      >
                        <span className="flex items-center gap-2 text-[1rem] text-ink">
                          <Volume2 className="size-4 shrink-0 text-primary/75" aria-hidden />
                          <span>{tt(f.label)}</span>
                        </span>
                        <span className="text-[1.125rem] font-bold tabular-nums text-ink">{rupees(f.amount)}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              )}

              {nextDue && (
                <button
                  type="button"
                  aria-label={nextDue.line.speak}
                  onClick={() => { speaker.cancel(); void speaker.speak(nextDue.line) }}
                  className="flex min-h-14 w-full items-center justify-between gap-3 rounded-2xl bg-sage/55 px-3.5 py-2.5 text-left transition hover:bg-sage"
                >
                  <span className="flex min-w-0 items-center gap-2.5">
                    <CalendarClock className="size-5 shrink-0 text-primary" aria-hidden />
                    <span className="min-w-0">
                      <span className="block text-[0.875rem] font-semibold text-primary-deep">{tt('Agli kisht')}</span>
                      <span className="block truncate text-[0.9375rem] text-ink">{dateLine(nextDue.dueOn).show}</span>
                    </span>
                  </span>
                  <span className="shrink-0 text-[1.25rem] font-bold tabular-nums text-ink">{rupees(nextDue.amount)}</span>
                </button>
              )}
            </div>
          }
        />
      )}

      {/* Voice CTA card ("Bolkar puchhiye", matching reference) */}
      <button
        type="button"
        onClick={() => askSakhi(true)}
        className="flex flex-col items-center gap-3 rounded-[1.25rem] bg-primary p-5 text-center text-surface shadow-[var(--shadow-card)] transition duration-150 hover:bg-primary-deep active:scale-[0.99]"
      >
        <span className="flex size-14 items-center justify-center rounded-full bg-surface text-primary shadow-sm">
          <Mic className="size-7" aria-hidden />
        </span>
        <span className="space-y-1">
          <span className="block text-[1.25rem] font-semibold">{tt('Bolkar puchhiye')}</span>
          <span className="block text-[0.9375rem] text-sage">
            {me.member_id ? tt('Boliye: “meri bachat batao”, “loan chahiye”, “aaj 1200 sabzi bechkar mile”')
              : tt('Boliye: “meeting shuru karo”, “sab aayi hain, sirf Deepa nahi aayi”, “do hazaar bank mein jama kiye”')}
          </span>
        </span>
        <span className="mt-1 inline-flex min-h-11 items-center gap-2 rounded-full bg-surface px-5 py-2 text-[0.9375rem] font-semibold text-primary">
          {tt('Sakhi se baat karein')}
          <ArrowRight className="size-4" aria-hidden />
        </span>
      </button>

      {/* Recent entries preview (from real diary data only) */}
      {me.member_id && (
        <section className="space-y-2.5">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-[1.125rem] font-semibold text-ink">{tt('Haal ki entries')}</h3>
            <button
              type="button"
              onClick={() => onGo('hisaab')}
              className="min-h-11 rounded-xl px-2.5 text-[0.9375rem] font-semibold text-primary hover:bg-sage/50"
            >
              {tt('Sab dekhiye')}
            </button>
          </div>
          {recentDiary.length > 0 ? (
            <div className="space-y-2.5">
              {recentDiary.map((r) => (
                <EntryRow
                  key={r.id}
                  title={r.note || (r.direction === 'in' ? tt('Kamaai') : tt('Kharch'))}
                  subtitle={tt('Kamaai diary')}
                  date={r.day}
                  amount={r.amount}
                  direction={r.direction === 'in' ? 'in' : 'out'}
                  directionWord={r.direction === 'in' ? 'Jama' : 'Kharch'}
                  onClick={() => onGo('hisaab')}
                />
              ))}
            </div>
          ) : (
            <Card className="flex items-center justify-between gap-3 py-4">
              <p className="text-[0.9375rem] text-ink-soft">{tt('Abhi diary mein koi entry nahi hai.')}</p>
              <button
                type="button"
                onClick={() => onGo('income')}
                className="min-h-11 shrink-0 rounded-xl bg-sage px-3.5 text-[0.9375rem] font-semibold text-primary hover:bg-sage/80"
              >
                {tt('Likhiye')}
              </button>
            </Card>
          )}
        </section>
      )}

      {/* Tidy action grid */}
      <section className="space-y-2.5">
        <h3 className="text-[1.125rem] font-semibold text-ink">{tt('Aapki suvidhaayein')}</h3>
        <div className="grid grid-cols-2 gap-3">
          {me.member_id && <ActionTile icon={HandCoins} label={tt('Mera loan')} onClick={() => onGo('loan')} />}
          <ActionTile
            icon={CircleCheck}
            label={tt('Manzoori')}
            badge={toSign.length > 0 ? String(toSign.length) : undefined}
            onClick={() => onGo('approvals')}
          />
          {me.member_id && <ActionTile icon={PiggyBank} label={tt('Mere lakshya')} onClick={() => onGo('goals')} />}
          {me.member_id && <ActionTile icon={Wallet} label={tt('Meri kamaai')} onClick={() => onGo('income')} />}
          {me.member_id && <ActionTile icon={Landmark} label={tt('Yojanaayein')} onClick={() => onGo('schemes')} />}
          {me.member_id && (
            <ActionTile
              icon={BookOpen}
              label={reading ? tt('Ban rahi hai…') : tt('Paasbook PDF')}
              disabled={reading}
              onClick={() => void openPassbook()}
            />
          )}
          {me.member_id && (
            <ActionTile
              icon={PhoneCall}
              label={calling ? tt('Call lag rahi…') : tt('Phone par suniye')}
              disabled={calling}
              onClick={() => void callMe()}
            />
          )}
          <ActionTile icon={ShieldCheck} label={tt('Meri jaankaari')} onClick={() => onGo('privacy')} />
          <ActionTile icon={Settings2} label={tt('Bhasha aur awaaz')} onClick={() => onGo('settings')} />
          {onManage && <ActionTile icon={UsersRound} label={tt('Samooh sambhaliye')} onClick={onManage} />}
          {Boolean(me.federations?.length) && (
            <ActionTile icon={Network} label={tt('Gram sangathan')} onClick={() => onGo('federation')} />
          )}
          {canScanQr() && <ActionTile icon={QrCode} label={tt('QR se manzoori')} onClick={() => onGo('scan')} />}
          {me.member_id && <ActionTile icon={IndianRupee} label={tt('UPI se bhariye')} onClick={() => onGo('pay')} />}
        </div>
      </section>

      {position && <ErrorNote>{error}</ErrorNote>}
    </PhoneFrame>
  )
}

function ActionTile({
  icon: Icon,
  label,
  badge,
  disabled,
  onClick,
}: {
  icon: typeof HandCoins
  label: string
  badge?: string
  disabled?: boolean
  onClick: () => void
}) {
  return (
    <button
      type="button"
      disabled={disabled}
      onClick={onClick}
      className="flex min-h-[4rem] items-center gap-2.5 rounded-2xl border border-line bg-surface px-3.5 py-3 text-left text-ink shadow-[var(--shadow-card)] transition duration-150 hover:border-primary/40 hover:bg-sage/30 active:scale-[0.99] disabled:opacity-55"
    >
      <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-sage text-primary">
        <Icon className="size-5" aria-hidden />
      </span>
      <span className="min-w-0 flex-1 text-[0.9375rem] font-semibold leading-snug break-words">{tt(label)}</span>
      {badge && (
        <span className="shrink-0 rounded-full bg-turmeric px-2 py-0.5 text-[0.75rem] font-bold text-ink">
          {tt(badge)}
        </span>
      )}
    </button>
  )
}
