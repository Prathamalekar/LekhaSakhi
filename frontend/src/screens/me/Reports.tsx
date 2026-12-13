// Her Reports tab (section 5):
// - Passbook summary + passbook PDF download (store/reports)
// - Income diary summary + SVG BarChart with explicit period label and plain factual summary (no advice)
// - Goals progress (store/planner)
import {
  ArrowDownLeft,
  ArrowUpRight,
  BarChart3,
  BookOpen,
  Download,
  PiggyBank,
  Volume2,
} from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { BarChart, type BarDatum } from '../../components/BarChart'
import { FilterChips, type FilterOption } from '../../components/FilterChips'
import { PhoneFrame } from '../../components/PhoneFrame'
import { EmptyState, ErrorState, LoadingState } from '../../components/States'
import { Badge, Button, Card, ErrorNote, rupees } from '../../components/ui'
import * as diary from '../../store/livelihoods'
import * as planner from '../../store/planner'
import * as reports from '../../store/reports'
import type { Goal, Income as IncomeOut, Me, PassbookSummary } from '../../store/types'
import { shown } from '../../store/types'
import { dateLine, say } from '../../voice/readback'
import { askSakhi } from '../../voice/sakhiBus'
import type { Speaker } from '../../voice/types'
import type { MeScreen } from './Khata'
import { t as tt } from '../../i18n'

type ChartPeriod = 'month' | 'all'

const CHART_PERIODS: FilterOption<ChartPeriod>[] = [
  { value: 'month', label: 'Is mahine' },
  { value: 'all', label: 'Haal ki entries' },
]

export function Reports({ me, speaker, onGo }: {
  me: Me
  speaker: Speaker
  onGo: (to: MeScreen) => void
}) {
  const [passbook, setPassbook] = useState<PassbookSummary | null>(null)
  const [income, setIncome] = useState<IncomeOut | null>(null)
  const [goals, setGoals] = useState<Goal[] | null>(null)
  const [period, setPeriod] = useState<ChartPeriod>('month')
  const [downloading, setDownloading] = useState(false)
  const [loading, setLoading] = useState(Boolean(me.member_id))
  const [error, setError] = useState<string | null>(null)
  const [reloadKey, setReloadKey] = useState(0)

  useEffect(() => {
    let alive = true
    if (!me.member_id) return
    void Promise.allSettled([
      reports.passbook(me.member_id),
      diary.income(me.member_id),
      planner.goals(me.member_id),
    ]).then(([pbRes, incRes, goalRes]) => {
      if (!alive) return
      let anyOk = false
      let firstErr: string | null = null
      if (pbRes.status === 'fulfilled') { setPassbook(pbRes.value); anyOk = true } else firstErr ??= shown(pbRes.reason)
      if (incRes.status === 'fulfilled') { setIncome(incRes.value); anyOk = true } else firstErr ??= shown(incRes.reason)
      if (goalRes.status === 'fulfilled') { setGoals(goalRes.value.goals); anyOk = true } else firstErr ??= shown(goalRes.reason)
      setError(anyOk ? null : firstErr)
      setLoading(false)
    })
    return () => { alive = false }
  }, [me.member_id, reloadKey])

  async function downloadPassbook() {
    if (!me.member_id) return
    setDownloading(true)
    setError(null)
    try {
      if (passbook) {
        speaker.cancel()
        void speaker.speak(passbook.line)
      }
      await reports.keepFile(await reports.passbookPdf(me.member_id), 'passbook.pdf')
    } catch (err) {
      setError(shown(err))
    } finally {
      setDownloading(false)
    }
  }

  const chartData = useMemo<{ bars: BarDatum[]; inTotal: number; outTotal: number; periodLabel: string }>(() => {
    const recent = income?.recent ?? []
    const now = new Date()
    const filtered = period === 'month'
      ? recent.filter((r) => {
          const d = new Date(`${r.day}T00:00:00`)
          return d.getFullYear() === now.getFullYear() && d.getMonth() === now.getMonth()
        })
      : recent

    // Group by day (up to 7 most recent days with entries so bars stay legible on 360px screens)
    const byDay = new Map<string, { inAmount: number; outAmount: number }>()
    let inTotal = 0
    let outTotal = 0
    for (const r of filtered) {
      const slot = byDay.get(r.day) ?? { inAmount: 0, outAmount: 0 }
      if (r.direction === 'in') { slot.inAmount += r.amount; inTotal += r.amount }
      else { slot.outAmount += r.amount; outTotal += r.amount }
      byDay.set(r.day, slot)
    }

    const sortedDays = [...byDay.entries()]
      .sort(([a], [b]) => a.localeCompare(b))
      .slice(-7)

    const bars: BarDatum[] = sortedDays.map(([day, val]) => ({
      label: day.slice(8, 10) + '/' + day.slice(5, 7),
      inAmount: val.inAmount,
      outAmount: val.outAmount,
    }))

    const periodLabel = period === 'month' ? 'Is mahine (diary)' : 'Pichhli entries (diary)'
    return { bars, inTotal, outTotal, periodLabel }
  }, [income, period])

  const passbookBars = useMemo<BarDatum[]>(() => {
    if (!passbook) return []
    return [
      { label: tt('Bachat'), inAmount: passbook.savings },
      { label: tt('Baaki loan'), inAmount: 0, outAmount: passbook.loan },
      { label: tt('Byaaj diya'), inAmount: 0, outAmount: passbook.interest_paid },
    ].filter((b) => b.inAmount > 0 || (b.outAmount ?? 0) > 0)
  }, [passbook])

  const lakh = income?.lakhpati
  const toMark = lakh ? Math.min(100, Math.round((lakh.yearly_estimate / lakh.mark) * 100)) : 0

  return (
    <PhoneFrame
      title={tt('Reports')}
      who={me.name}
      online={loading ? null : !error}
      speaker={speaker}
      help={say('route_to_passbook')}
      sayOnOpen={false}
      onMic={() => askSakhi(true)}
    >
      {loading && <LoadingState label={tt('Reports taiyaar ho rahi hain…')} />}
      {!loading && error && !passbook && !income && (
        <ErrorState
          message={error}
          onRetry={() => { setError(null); setLoading(true); setReloadKey((k) => k + 1) }}
        />
      )}

      {!loading && !me.member_id && (
        <EmptyState
          icon={BarChart3}
          title={tt('Sadasya passbook uplabdh nahi')}
          message="Yeh khata sadasya ke roop mein juda nahi hai."
        />
      )}

      {/* 1. Passbook summary + PDF download */}
      {passbook && (
        <Card className="space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div className="min-w-0">
              <p className="flex items-center gap-2 text-[1.125rem] font-semibold text-ink">
                <BookOpen className="size-5 text-primary" aria-hidden />
                {tt('Meri passbook')}
              </p>
              <p className="mt-0.5 text-[0.875rem] text-ink-soft">
                {dateLine(passbook.start).show} {tt('se')} {dateLine(passbook.end).show} {tt('tak')}
              </p>
            </div>
            <button
              type="button"
              onClick={() => { speaker.cancel(); void speaker.speak(passbook.line) }}
              aria-label={passbook.line.speak}
              className="inline-flex min-h-11 items-center gap-1.5 rounded-xl bg-sage px-3 text-[0.9375rem] font-semibold text-primary hover:bg-sage/80"
            >
              <Volume2 className="size-4" aria-hidden />
              <span>{tt('Suniye')}</span>
            </button>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="rounded-2xl bg-in-soft/75 p-3.5">
              <span className="flex items-center gap-1 text-[0.875rem] font-medium text-in">
                <ArrowDownLeft className="size-4" aria-hidden /> {tt('Kul bachat (Jama)')}
              </span>
              <p className="mt-1 text-[1.5rem] font-bold tabular-nums text-in">{rupees(passbook.savings)}</p>
            </div>
            <div className="rounded-2xl bg-ivory p-3.5 border border-line">
              <span className="flex items-center gap-1 text-[0.875rem] font-medium text-ink-soft">
                <ArrowUpRight className="size-4 text-out" aria-hidden /> {tt('Baaki loan')}
              </span>
              <p className="mt-1 text-[1.5rem] font-bold tabular-nums text-ink">{rupees(passbook.loan)}</p>
            </div>
          </div>

          {(passbook.interest_paid > 0 || passbook.fines_paid > 0) && (
            <div className="flex flex-wrap gap-4 border-t border-line pt-3 text-[0.9375rem] text-ink-soft">
              <span>{tt('Byaaj diya:')} <b className="tabular-nums text-ink">{rupees(passbook.interest_paid)}</b></span>
              <span>{tt('Jurmaana diya:')} <b className="tabular-nums text-ink">{rupees(passbook.fines_paid)}</b></span>
            </div>
          )}

          <Button icon={Download} className="w-full" disabled={downloading} onClick={() => void downloadPassbook()}>
            {downloading ? tt('Passbook ban rahi hai…') : tt('Passbook PDF dekhiye')}
          </Button>
        </Card>
      )}

      {/* Passbook SVG bar chart */}
      {passbook && passbookBars.length > 0 && (
        <BarChart
          title={tt('Khata saar')}
          period={`${dateLine(passbook.start).show} – ${dateLine(passbook.end).show}`}
          data={passbookBars}
          inLabel="Bachat (Jama)"
          outLabel="Baaki / Byaaj"
          summary={`Kul bachat ${rupees(passbook.savings)} aur baaki loan ${rupees(passbook.loan)}.`}
        />
      )}

      {/* 2. Income diary summary & SVG BarChart */}
      {income && (
        <section className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-[1.25rem] font-semibold text-ink">{tt('Kamaai aur kharch (12 mahine)')}</h2>
            <button
              type="button"
              onClick={() => onGo('income')}
              className="min-h-11 rounded-xl px-2.5 text-[0.9375rem] font-semibold text-primary hover:bg-sage/50"
            >
              {tt('Diary kholein')}
            </button>
          </div>

          <div className="grid grid-cols-3 gap-2.5">
            <Card className="p-3.5">
              <p className="text-[0.8125rem] font-medium text-ink-soft">{tt('Kamaai')}</p>
              <p className="mt-1 text-[1.25rem] font-bold tabular-nums text-in">+{rupees(income.income)}</p>
            </Card>
            <Card className="p-3.5">
              <p className="text-[0.8125rem] font-medium text-ink-soft">{tt('Kharch')}</p>
              <p className="mt-1 text-[1.25rem] font-bold tabular-nums text-out">−{rupees(income.costs)}</p>
            </Card>
            <Card className="p-3.5">
              <p className="text-[0.8125rem] font-medium text-ink-soft">{tt('Bacha')}</p>
              <p className="mt-1 text-[1.25rem] font-bold tabular-nums text-ink">{rupees(income.net)}</p>
            </Card>
          </div>

          <FilterChips options={CHART_PERIODS} value={period} onChange={setPeriod} label={tt('Chart samay')} />

          <BarChart
            title={tt('Diary ka chart')}
            period={chartData.periodLabel}
            data={chartData.bars}
            inLabel="Kamaai (Jama)"
            outLabel="Kharch"
            summary={
              chartData.bars.length > 0
                ? `${period === 'month' ? 'Is mahine' : 'In entries mein'} kamaai ${rupees(chartData.inTotal)} aur kharch ${rupees(chartData.outTotal)}.`
                : undefined
            }
          />

          {lakh && (
            <Card className="space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <p className="text-[1rem] font-semibold text-ink">{tt('Lakhpati Didi ki or (andaaza)')}</p>
                <Badge tone="amber">{toMark}%</Badge>
              </div>
              <div className="h-3.5 overflow-hidden rounded-full bg-ivory border border-line" role="progressbar" aria-valuenow={toMark} aria-valuemin={0} aria-valuemax={100}>
                <div className="h-full rounded-full bg-turmeric transition-all duration-300" style={{ width: `${toMark}%` }} />
              </div>
              <p className="text-[0.9375rem] tabular-nums text-ink-soft">
                {tt('Saal bhar ka andaaza')} <b className="text-ink">{rupees(lakh.yearly_estimate)}</b> / {rupees(lakh.mark)} · {lakh.seasons_recorded} / {lakh.seasons_needed} {tt('mausam')}
              </p>
            </Card>
          )}
        </section>
      )}

      {/* 3. Goals progress */}
      {goals && (
        <section className="space-y-3">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-[1.25rem] font-semibold text-ink">{tt('Mere lakshya')}</h2>
            <button
              type="button"
              onClick={() => onGo('goals')}
              className="min-h-11 rounded-xl px-2.5 text-[0.9375rem] font-semibold text-primary hover:bg-sage/50"
            >
              {tt('Sab dekhiye')}
            </button>
          </div>
          {goals.length === 0 ? (
            <EmptyState
              icon={PiggyBank}
              title={tt('Abhi koi lakshya nahi')}
              message={say('sakhi_no_goals').show}
              line={say('sakhi_no_goals')}
              speaker={speaker}
              action={<Button kind="secondary" onClick={() => onGo('goals')}>{tt('Naya lakshya banaiye')}</Button>}
            />
          ) : (
            <div className="space-y-3">
              {goals.map((g) => {
                const filled = g.amount ? Math.min(100, Math.round((g.saved / g.amount) * 100)) : 0
                return (
                  <button
                    key={g.goal_id}
                    type="button"
                    aria-label={g.line.speak}
                    onClick={() => { speaker.cancel(); void speaker.speak(g.line) }}
                    className="w-full space-y-2.5 rounded-[1.125rem] border border-line bg-surface p-4 text-left shadow-[var(--shadow-card)] transition hover:border-primary/40"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate text-[1.0625rem] font-semibold text-ink">{g.title}</span>
                      <Badge tone={g.status === 'reached' ? 'green' : g.status === 'behind' ? 'amber' : 'primary'}>
                        {filled}%
                      </Badge>
                    </div>
                    <div className="h-3 overflow-hidden rounded-full bg-ivory border border-line" role="progressbar" aria-valuenow={filled} aria-valuemin={0} aria-valuemax={100}>
                      <div className="h-full rounded-full bg-primary" style={{ width: `${filled}%` }} />
                    </div>
                    <p className="text-[0.9375rem] tabular-nums text-ink-soft">
                      <b className="text-ink">{rupees(g.saved)}</b> / {rupees(g.amount)} · {g.target_date} {tt('tak')}
                    </p>
                  </button>
                )
              })}
            </div>
          )}
        </section>
      )}

      {passbook && <ErrorNote>{error}</ErrorNote>}
    </PhoneFrame>
  )
}
