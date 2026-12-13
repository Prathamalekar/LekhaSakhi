// Her Hisaab tab (section 5): entries from what the store gives today (diary entries, loan
// schedule instalments, and savings positions), with client-side Aaj / Is hafte / Is mahine / Sab
// filters, search, and an entry detail sheet showing sync state and honest "Sudhaar maangiye" (Jald).
import {
  HandCoins,
  PiggyBank,
  Plus,
  ReceiptText,
  Volume2,
  Wallet,
  X,
  type LucideIcon,
} from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { EntryRow } from '../../components/EntryRow'
import { FilterChips, type FilterOption } from '../../components/FilterChips'
import { PhoneFrame } from '../../components/PhoneFrame'
import { SearchField } from '../../components/SearchField'
import { EmptyState, ErrorState, LoadingState } from '../../components/States'
import { SyncBadge, type SyncState } from '../../components/SyncBadge'
import { Button, Card, rupees } from '../../components/ui'
import { khataFigures } from '../../flow/myBooks'
import * as diary from '../../store/livelihoods'
import * as mine from '../../store/me'
import type { Income as IncomeOut, Line, Me, Position } from '../../store/types'
import { shown } from '../../store/types'
import { dateLine, say } from '../../voice/readback'
import { askSakhi } from '../../voice/sakhiBus'
import type { Listener, Speaker } from '../../voice/types'
import type { MeScreen } from './Khata'
import { DisputeForm } from './Disputes'
import { t as tt } from '../../i18n'

type Period = 'today' | 'week' | 'month' | 'all'

const PERIODS: FilterOption<Period>[] = [
  { value: 'today', label: 'Aaj' },
  { value: 'week', label: 'Is hafte' },
  { value: 'month', label: 'Is mahine' },
  { value: 'all', label: 'Sab' },
]

interface HisaabItem {
  id: string
  icon: LucideIcon
  title: string
  category: string
  date: string | null
  amount: number
  direction: 'in' | 'out' | 'neutral'
  directionWord: string
  recordedBy: string
  syncState: SyncState
  line?: Line
}

function inPeriod(iso: string | null, period: Period): boolean {
  if (period === 'all') return true
  if (!iso) return false
  const now = new Date()
  const todayIso = now.toISOString().slice(0, 10)
  if (period === 'today') return iso === todayIso
  const d = new Date(`${iso}T00:00:00`)
  const diffDays = (now.getTime() - d.getTime()) / (1000 * 60 * 60 * 24)
  if (period === 'week') return diffDays >= -1 && diffDays <= 7
  return d.getFullYear() === now.getFullYear() && d.getMonth() === now.getMonth()
}

export function Hisaab({ me, speaker, listener = null, onGo }: {
  me: Me
  speaker: Speaker
  listener?: Listener | null
  onGo: (to: MeScreen) => void
}) {
  const [period, setPeriod] = useState<Period>('all')
  const [query, setQuery] = useState('')
  const [income, setIncome] = useState<IncomeOut | null>(null)
  const [loans, setLoans] = useState<mine.MyLoan[]>([])
  const [position, setPosition] = useState<Position | null>(null)
  const [stale, setStale] = useState(false)
  const [loading, setLoading] = useState(Boolean(me.member_id))
  const [error, setError] = useState<string | null>(null)
  const [selected, setSelected] = useState<HisaabItem | null>(null)
  const [reloadKey, setReloadKey] = useState(0)

  useEffect(() => {
    let alive = true
    if (!me.member_id) return
    void Promise.allSettled([
      diary.income(me.member_id),
      mine.loans(me.member_id),
      mine.khata(me.member_id),
    ]).then(([incRes, loanRes, khataRes]) => {
      if (!alive) return
      let anyOk = false
      let anyStale = false
      let firstErr: string | null = null

      if (incRes.status === 'fulfilled') {
        setIncome(incRes.value)
        anyOk = true
      } else {
        firstErr ??= shown(incRes.reason)
      }
      if (loanRes.status === 'fulfilled') {
        setLoans(loanRes.value.value)
        anyStale = anyStale || loanRes.value.stale
        anyOk = true
      } else {
        firstErr ??= shown(loanRes.reason)
      }
      if (khataRes.status === 'fulfilled') {
        setPosition(khataRes.value.value)
        anyStale = anyStale || khataRes.value.stale
        anyOk = true
      } else {
        firstErr ??= shown(khataRes.reason)
      }

      setStale(anyStale)
      setError(anyOk ? null : firstErr)
      setLoading(false)
    })
    return () => { alive = false }
  }, [me.member_id, reloadKey])

  const items = useMemo<HisaabItem[]>(() => {
    const out: HisaabItem[] = []
    const actNames = Object.fromEntries((income?.activities ?? []).map((a) => [a.id, a.name || a.kind]))
    const syncState: SyncState = stale ? 'stale' : 'sent'

    for (const r of income?.recent ?? []) {
      const cat = r.activity_id ? actNames[r.activity_id] || 'Kamaai diary' : 'Kamaai diary'
      out.push({
        id: `diary:${r.id}`,
        icon: Wallet,
        title: r.note || cat,
        category: cat,
        date: r.day,
        amount: r.amount,
        direction: r.direction === 'in' ? 'in' : 'out',
        directionWord: r.direction === 'in' ? 'Jama' : 'Kharch',
        recordedBy: me.name,
        syncState,
      })
    }

    for (const { loan } of loans) {
      for (const inst of loan.current) {
        const paid = inst.paid_principal + inst.paid_interest
        const total = inst.principal + inst.interest
        if (paid > 0) {
          out.push({
            id: `loan:${loan.id}:paid:${inst.number}`,
            icon: HandCoins,
            title: tt('Loan kisht #{0}', inst.number),
            category: 'Loan vaapsi',
            date: inst.due_on,
            amount: paid,
            direction: 'out',
            directionWord: paid >= total ? 'Kisht jama' : 'Aanshik jama',
            recordedBy: 'Samooh ki baithak',
            syncState,
          })
        } else if (loan.status === 'active') {
          out.push({
            id: `loan:${loan.id}:due:${inst.number}`,
            icon: HandCoins,
            title: tt('Agli kisht #{0}', inst.number),
            category: 'Loan schedule',
            date: inst.due_on,
            amount: total,
            direction: 'neutral',
            directionWord: 'Baaki',
            recordedBy: 'Samooh ki baithak',
            syncState,
          })
        }
      }
    }

    if (position) {
      for (const f of khataFigures(position)) {
        if (f.amount <= 0) continue
        out.push({
          id: `khata:${f.key}`,
          icon: PiggyBank,
          title: f.label,
          category: 'Samooh khata',
          date: null,
          amount: f.amount,
          direction: f.key.startsWith('savings') || f.key === 'dividend' ? 'in' : 'out',
          directionWord: f.key.startsWith('savings') ? 'Bachat' : 'Baaki',
          recordedBy: 'Samooh ki baithak',
          syncState,
          line: f.line,
        })
      }
    }

    return out.sort((a, b) => (b.date ?? '').localeCompare(a.date ?? ''))
  }, [income, loans, position, stale, me.name])

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    return items.filter((item) => {
      if (!inPeriod(item.date, period)) return false
      if (!q) return true
      return (
        item.title.toLowerCase().includes(q) ||
        item.category.toLowerCase().includes(q) ||
        item.directionWord.toLowerCase().includes(q) ||
        (item.date ?? '').includes(q)
      )
    })
  }, [items, period, query])

  return (
    <PhoneFrame
      title={tt('Hisaab')}
      who={me.name}
      online={loading ? null : !stale}
      speaker={speaker}
      help={say('me_help_khata')}
      sayOnOpen={false}
      onMic={() => askSakhi(true)}
    >
      {stale && (
        <div role="status" className="flex flex-wrap items-center gap-2 rounded-2xl border border-turmeric/50 bg-turmeric-soft px-4 py-3 text-[0.9375rem] text-ink">
          <SyncBadge state="stale" />
          <span>{say('me_offline').show}</span>
        </div>
      )}

      <SearchField value={query} onChange={setQuery} placeholder={tt('Entries khojiye…')} ariaLabel={tt('Hisaab khojiye')} />
      <FilterChips options={PERIODS} value={period} onChange={setPeriod} label={tt('Samay chuniye')} />

      {loading && <LoadingState label={tt('Aapka hisaab load ho raha hai…')} />}
      {!loading && error && (
        <ErrorState
          message={error}
          onRetry={() => { setError(null); setLoading(true); setReloadKey((k) => k + 1) }}
        />
      )}

      {!loading && !error && filtered.length === 0 && (
        <EmptyState
          icon={ReceiptText}
          title={tt('Koi entry nahi mili')}
          message={
            period !== 'all' || query
              ? 'Is filter mein koi entry nahi hai. "Sab" chuniye ya nayi entry likhiye.'
              : 'Abhi koi entry darj nahi hai. Kamaai diary mein apni pehli entry likhiye.'
          }
          action={
            period !== 'all' || query ? (
              <Button kind="secondary" onClick={() => { setPeriod('all'); setQuery('') }}>{tt('Sab dekhiye')}</Button>
            ) : me.member_id ? (
              <Button icon={Plus} onClick={() => onGo('income')}>{tt('Kamaai diary mein likhiye')}</Button>
            ) : undefined
          }
        />
      )}

      {!loading && filtered.length > 0 && (
        <ul className="space-y-2.5">
          {filtered.map((item) => (
            <li key={item.id}>
              <EntryRow
                icon={item.icon}
                title={tt(item.title)}
                subtitle={tt(item.category)}
                date={item.date ? dateLine(item.date).show : 'Kul sthiti'}
                amount={item.amount}
                direction={item.direction}
                directionWord={item.directionWord}
                syncState={item.syncState === 'stale' ? 'stale' : undefined}
                onClick={() => setSelected(item)}
              />
            </li>
          ))}
        </ul>
      )}

      {/* Detail sheet: what, when, how much, who recorded it, sync state, and "Galat hai? Sudhaar maangiye" */}
      {selected && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="entry-detail-title"
          className="fixed inset-0 z-50 flex items-end justify-center bg-ink/40 sm:items-center sm:p-4"
        >
          <button type="button" tabIndex={-1} aria-label={tt('Band')} className="absolute inset-0 cursor-default" onClick={() => setSelected(null)} />
          <div
            className="relative w-full max-w-lg animate-fade-up space-y-4 rounded-t-[1.5rem] border border-line bg-surface p-5 pb-[calc(1.5rem+env(safe-area-inset-bottom))] shadow-2xl sm:rounded-[1.5rem]"
          >
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <p className="text-[0.875rem] font-medium text-ink-soft">{tt(selected.category)}</p>
                <h2 id="entry-detail-title" className="text-[1.375rem] font-semibold text-ink">{tt(selected.title)}</h2>
              </div>
              <button
                type="button"
                onClick={() => setSelected(null)}
                aria-label={tt('Band karein')}
                className="flex min-h-11 items-center gap-1 rounded-2xl border border-line px-3 text-[0.9375rem] font-semibold text-ink-soft hover:bg-sage/40"
              >
                <X className="size-4" aria-hidden />
                <span>{tt('Band')}</span>
              </button>
            </div>

            <Card className="bg-ivory/70">
              <p className="text-[0.875rem] font-medium text-ink-soft">{tt(selected.directionWord)}</p>
              <p className={`mt-1 text-[2rem] font-bold tabular-nums ${selected.direction === 'in' ? 'text-in' : selected.direction === 'out' ? 'text-out' : 'text-ink'}`}>
                {selected.direction === 'in' ? '+' : selected.direction === 'out' ? '−' : ''}
                {rupees(selected.amount)}
              </p>
            </Card>

            <dl className="divide-y divide-line text-[1rem]">
              <div className="flex justify-between gap-4 py-2.5">
                <dt className="text-ink-soft">{tt('Tareekh')}</dt>
                <dd className="font-semibold text-ink">{selected.date ? dateLine(selected.date).show : tt('Aaj tak ka kul')}</dd>
              </div>
              <div className="flex justify-between gap-4 py-2.5">
                <dt className="text-ink-soft">{tt('Kisne likha')}</dt>
                <dd className="font-semibold text-ink">{tt(selected.recordedBy)}</dd>
              </div>
              <div className="flex items-center justify-between gap-4 py-2.5">
                <dt className="text-ink-soft">{tt('Sthiti')}</dt>
                <dd><SyncBadge state={selected.syncState} /></dd>
              </div>
            </dl>

            <p className="text-[0.875rem] text-ink-soft">
              {tt('Khaate ki entries mitai nahi jaati; koi galti ho to baithak mein sudhaar ka prastaav rakha jaata hai.')}
            </p>

            <div className="space-y-2.5 pt-1">
              {selected.line && (
                <Button
                  kind="secondary"
                  icon={Volume2}
                  className="w-full"
                  onClick={() => { speaker.cancel(); void speaker.speak(selected.line!) }}
                >
                  {tt('Awaaz mein suniye')}
                </Button>
              )}
              {me.member_id && !selected.id.startsWith('diary:') && (
                <DisputeForm memberId={me.member_id} about={selected.title} speaker={speaker} listener={listener} />
              )}
              {me.member_id && (
                <Button kind="ghost" className="w-full" onClick={() => onGo('disputes')}>{tt('Meri shikayatein')}</Button>
              )}
            </div>
          </div>
        </div>
      )}
    </PhoneFrame>
  )
}
