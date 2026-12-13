// My income (section 1, section 5, section 11.2): her own voice diary of income and costs.
// Never part of the group's books; only she sees it. Every entry is read back and saved only
// after her "haan". Supports "Badliye" (re-edit before confirming). Her own diary: nothing to dispute.
// Her plan to grow her work and the Aajeevika file are in LivelihoodPlan.
import { ArrowDownLeft, ArrowUpRight, CheckCircle2, Mic, Plus, Volume2, Wallet, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { EntryRow } from '../../components/EntryRow'
import { PhoneFrame } from '../../components/PhoneFrame'
import { EmptyState, ErrorState, LoadingState } from '../../components/States'
import { SummaryCard } from '../../components/SummaryCard'
import { SyncBadge } from '../../components/SyncBadge'
import { Badge, Button, Card, ErrorNote, Field, inputClass, rupees } from '../../components/ui'
import * as diary from '../../store/livelihoods'
import type { Income as IncomeOut, IncomeEntry, Line, Me } from '../../store/types'
import { shown } from '../../store/types'
import { dateLine, say } from '../../voice/readback'
import { askSakhi } from '../../voice/sakhiBus'
import type { Listener, Speaker } from '../../voice/types'
import { HaanCard } from './HaanCard'
import { LivelihoodPlan } from './LivelihoodPlan'
import { t as tt } from '../../i18n'

const ACTIVITY: Record<string, string> = {
  farming: 'Kheti',
  dairy: 'Doodh',
  goats: 'Bakri',
  poultry: 'Murgi',
  fishery: 'Machhli',
  tailoring: 'Silai',
  shop: 'Dukaan',
  labour: 'Mazdoori',
  crafts: 'Hastkala',
  food: 'Khaana',
  services: 'Seva',
  other: 'Aur kuch',
}

export function Income({ me, speaker, listener, onBack }: {
  me: Me
  speaker: Speaker
  listener: Listener | null
  onBack: () => void
}) {
  const [out, setOut] = useState<IncomeOut | null>(null)
  const [loading, setLoading] = useState(Boolean(me.member_id))
  const [adding, setAdding] = useState(false)
  const [draft, setDraft] = useState<{ direction: 'in' | 'out'; amount: string; note: string; activity: string }>({
    direction: 'in',
    amount: '',
    note: '',
    activity: '',
  })
  const [newKind, setNewKind] = useState('')
  const [asking, setAsking] = useState<{ id: string; line: Line } | null>(null)
  const [savedNote, setSavedNote] = useState<string | null>(null)
  const [selected, setSelected] = useState<IncomeEntry | null>(null)
  const [error, setError] = useState<string | null>(null)

  const [version, setVersion] = useState(0)
  const load = () => setVersion((v) => v + 1)

  useEffect(() => {
    let alive = true
    if (me.member_id) {
      diary.income(me.member_id).then(
        (o) => { if (alive) { setOut(o); setLoading(false) } },
        (e) => { if (alive) { setError(shown(e)); setLoading(false) } },
      )
    }
    return () => { alive = false }
  }, [me.member_id, version])

  async function readBack() {
    const amount = Number(draft.amount)
    if (!me.member_id || !Number.isInteger(amount) || amount <= 0) return
    setError(null)
    setSavedNote(null)
    try {
      const r = await diary.logIncome(me.member_id, {
        direction: draft.direction,
        amount,
        note: draft.note.trim(),
        activity_id: draft.activity || null,
      })
      setAsking({ id: r.entry_id, line: r.line })
    } catch (err) {
      setError(shown(err))
    }
  }

  async function answer(said: { text?: string; decision?: 'yes' | 'no' }) {
    if (!asking) return
    const r = await diary.answerEntry(asking.id, said)
    speaker.cancel()
    void speaker.speak(r.line)
    if (r.result !== 'unclear') {
      if (r.result === 'kept') setSavedNote(`Jud gaya: ${rupees(Number(draft.amount))}`)
      setAsking(null)
      setAdding(false)
      setDraft({ ...draft, amount: '', note: '' })
      load()
    }
  }

  /** Drop unconfirmed draft and return to edit form with values preserved. */
  async function editBeforeConfirm() {
    if (!asking) return
    await diary.answerEntry(asking.id, { decision: 'no' })
    setAsking(null)
    setAdding(true)
  }

  async function addActivity() {
    if (!me.member_id || !newKind) return
    try {
      await diary.addActivity(me.member_id, { kind: newKind, name: ACTIVITY[newKind] })
      setNewKind('')
      load()
    } catch (err) {
      setError(shown(err))
    }
  }

  const lakh = out?.lakhpati
  const toMark = lakh ? Math.min(100, Math.round((lakh.yearly_estimate / lakh.mark) * 100)) : 0
  const names = Object.fromEntries((out?.activities ?? []).map((a) => [a.id, a.name || ACTIVITY[a.kind] || a.kind]))

  return (
    <PhoneFrame
      title={tt('Meri kamaai')}
      who={me.name}
      online={null}
      speaker={speaker}
      help={say('me_help_income')}
      onBack={onBack}
      onMic={() => askSakhi(true)}
      action={{ label: tt('Likhiye'), icon: Plus, onClick: () => { setSavedNote(null); setAdding(true) } }}
    >
      {loading && <LoadingState label={tt('Kamaai diary load ho rahi hai…')} />}
      {!loading && error && !out && (
        <ErrorState message={error} onRetry={() => { setError(null); setLoading(true); load() }} />
      )}

      {out && (
        <SummaryCard
          title={tt('Diary mein bacha (12 mahine)')}
          period="12 mahine"
          mainAmount={out.net}
          mainSubtitle="Sunne ke liye rakam chhuiye"
          mainAriaLabel={out.line.speak}
          onSpeakMain={() => { speaker.cancel(); void speaker.speak(out.line) }}
          metrics={[
            { label: tt('Kamaai'), amount: out.income, direction: 'in', wordLabel: 'Jama' },
            { label: tt('Kharch'), amount: out.costs, direction: 'out', wordLabel: 'Kharch' },
          ]}
        />
      )}

      {/* Voice entry prompt matching reference ("Aaj 1200 rupaye sabzi bechkar mile") */}
      <button
        type="button"
        onClick={() => askSakhi(true)}
        className="flex items-center gap-3.5 rounded-[1.125rem] bg-primary p-4 text-left text-surface shadow-[var(--shadow-card)] transition hover:bg-primary-deep"
      >
        <span className="flex size-12 shrink-0 items-center justify-center rounded-full bg-surface text-primary">
          <Mic className="size-6" aria-hidden />
        </span>
        <span className="min-w-0 flex-1">
          <span className="block text-[1.0625rem] font-semibold">{tt('Bolkar entry karein')}</span>
          <span className="block text-[0.875rem] text-sage">{tt('Jaise: “Aaj 1200 sabzi bechkar mile”')}</span>
        </span>
      </button>

      {savedNote && (
        <div className="animate-pop flex items-center gap-2.5 rounded-2xl border border-in/30 bg-in-soft px-4 py-3 text-[1rem] font-semibold text-in">
          <CheckCircle2 className="size-5 shrink-0" aria-hidden />
          <span>{tt(savedNote)}</span>
        </div>
      )}

      {lakh && (
        <Card className="space-y-2.5">
          <div className="flex items-center justify-between gap-2">
            <p className="text-[1rem] font-semibold text-ink">{tt('Lakhpati Didi ki or (andaaza)')}</p>
            <Badge tone="amber">{toMark}%</Badge>
          </div>
          <div className="h-3.5 overflow-hidden rounded-full border border-line bg-ivory" role="progressbar" aria-valuenow={toMark} aria-valuemin={0} aria-valuemax={100}>
            <div className="h-full rounded-full bg-turmeric transition-all duration-300" style={{ width: `${toMark}%` }} />
          </div>
          <p className="text-[0.9375rem] tabular-nums text-ink-soft">
            {tt('Saal bhar ka andaaza')} <b className="text-ink">{rupees(lakh.yearly_estimate)}</b> / {rupees(lakh.mark)} · {lakh.seasons_recorded} / {lakh.seasons_needed} {tt('mausam')}
          </p>
        </Card>
      )}

      {out && me.member_id && (
        <LivelihoodPlan memberId={me.member_id} activities={out.activities} kinds={out.kinds}
          names={(kind) => ACTIVITY[kind] ?? kind} speaker={speaker} listener={listener} />
      )}

      {adding && !asking && (
        <Card className="space-y-4 border-primary/35 animate-fade-up">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-[1.25rem] font-semibold text-ink">{tt('Nayi entry likhiye')}</h2>
            <button
              type="button"
              onClick={() => setAdding(false)}
              className="inline-flex min-h-10 items-center gap-1 rounded-xl px-2.5 text-[0.9375rem] font-semibold text-ink-soft hover:bg-sage/40"
            >
              <X className="size-4" aria-hidden /> {tt('Band')}
            </button>
          </div>

          <div className="grid grid-cols-2 gap-2.5">
            {(['in', 'out'] as const).map((d) => {
              const active = draft.direction === d
              return (
                <button
                  key={d}
                  type="button"
                  aria-pressed={active}
                  onClick={() => setDraft({ ...draft, direction: d })}
                  className={`flex min-h-12 items-center justify-center gap-2 rounded-2xl border font-semibold transition ${
                    active
                      ? d === 'in'
                        ? 'border-in bg-in text-surface'
                        : 'border-out bg-out text-surface'
                      : 'border-line bg-ivory text-ink hover:bg-sage/40'
                  }`}
                >
                  {d === 'in' ? <ArrowDownLeft className="size-5" aria-hidden /> : <ArrowUpRight className="size-5" aria-hidden />}
                  <span>{d === 'in' ? tt('Kamaai (Jama)') : tt('Kharch')}</span>
                </button>
              )
            })}
          </div>

          <Field label={tt('Kitne rupaye (₹)')}>
            <input
              inputMode="numeric"
              value={draft.amount}
              onChange={(e) => setDraft({ ...draft, amount: e.target.value.replace(/\D/g, '') })}
              placeholder="0"
              className={`${inputClass} text-[1.375rem] font-bold tabular-nums`}
            />
          </Field>

          {out && out.activities.length > 0 && (
            <Field label={tt('Kis kaam se')}>
              <select value={draft.activity} onChange={(e) => setDraft({ ...draft, activity: e.target.value })} className={inputClass}>
                <option value="">{tt('Chuniye…')}</option>
                {out.activities.map((a) => <option key={a.id} value={a.id}>{names[a.id]}</option>)}
              </select>
            </Field>
          )}

          <Field label={tt('Kya (jaise "sabzi bechi" ya "doodh becha")')}>
            <input value={draft.note} onChange={(e) => setDraft({ ...draft, note: e.target.value })} className={inputClass} />
          </Field>

          <div className="flex flex-wrap gap-2.5">
            <Button className="flex-1" icon={Volume2} onClick={() => void readBack()} disabled={!draft.amount}>
              {tt('Padh kar sunaiye')}
            </Button>
            <Button kind="ghost" onClick={() => setAdding(false)}>{tt('Band karein')}</Button>
          </div>
        </Card>
      )}

      {asking && (
        <HaanCard
          line={asking.line}
          speaker={speaker}
          listener={listener}
          onAnswer={answer}
          onEdit={editBeforeConfirm}
        />
      )}

      {/* Entries list */}
      {!loading && out && (
        <section className="space-y-2.5">
          <h3 className="text-[1.125rem] font-semibold text-ink">{tt('Haal ki entries')}</h3>
          {out.recent.length === 0 ? (
            <EmptyState
              icon={Wallet}
              title={tt('Diary abhi khaali hai')}
              message='Upar "Bolkar entry karein" ya neeche "Likhiye" dabakar apni pehli kamaai ya kharch likhiye.'
            />
          ) : (
            <ul className="space-y-2.5">
              {out.recent.map((r) => (
                <li key={r.id}>
                  <EntryRow
                    title={r.note || (r.activity_id ? names[r.activity_id] : r.direction === 'in' ? tt('Kamaai') : tt('Kharch'))}
                    subtitle={r.activity_id ? names[r.activity_id] : tt('Diary')}
                    date={dateLine(r.day).show}
                    amount={r.amount}
                    direction={r.direction === 'in' ? 'in' : 'out'}
                    directionWord={r.direction === 'in' ? 'Jama' : 'Kharch'}
                    onClick={() => setSelected(r)}
                  />
                </li>
              ))}
            </ul>
          )}
        </section>
      )}

      {/* Add new livelihood activity */}
      <Card className="space-y-2.5">
        <p className="text-[0.9375rem] font-semibold text-ink">{tt('Naya kaam jodiye')}</p>
        <div className="flex gap-2">
          <select value={newKind} onChange={(e) => setNewKind(e.target.value)} className={inputClass} aria-label={tt('Naya kaam')}>
            <option value="">{tt('Kaam chuniye…')}</option>
            {(out?.kinds ?? []).map((k) => <option key={k} value={k}>{ACTIVITY[k] ?? k}</option>)}
          </select>
          <Button kind="secondary" onClick={() => void addActivity()} disabled={!newKind}>{tt('Jodiye')}</Button>
        </div>
      </Card>

      {selected && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="diary-detail-title"
          className="fixed inset-0 z-50 flex items-end justify-center bg-ink/40 sm:items-center sm:p-4"
        >
          <button type="button" tabIndex={-1} aria-label={tt('Band')} className="absolute inset-0 cursor-default" onClick={() => setSelected(null)} />
          <div
            className="relative w-full max-w-lg animate-fade-up space-y-4 rounded-t-[1.5rem] border border-line bg-surface p-5 pb-[calc(1.5rem+env(safe-area-inset-bottom))] shadow-2xl sm:rounded-[1.5rem]"
          >
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="text-[0.875rem] text-ink-soft">
                  {selected.activity_id ? names[selected.activity_id] : tt('Kamaai diary')}
                </p>
                <h2 id="diary-detail-title" className="text-[1.25rem] font-semibold text-ink">
                  {selected.note || (selected.direction === 'in' ? tt('Kamaai') : tt('Kharch'))}
                </h2>
              </div>
              <button
                type="button"
                onClick={() => setSelected(null)}
                className="inline-flex min-h-11 items-center gap-1 rounded-xl border border-line px-3 text-[0.9375rem] font-semibold text-ink-soft hover:bg-sage/40"
              >
                <X className="size-4" aria-hidden /> {tt('Band')}
              </button>
            </div>

            <Card className="bg-ivory">
              <p className="text-[0.875rem] text-ink-soft">{selected.direction === 'in' ? tt('Jama (Kamaai)') : tt('Kharch')}</p>
              <p className={`mt-1 text-[2rem] font-bold tabular-nums ${selected.direction === 'in' ? 'text-in' : 'text-out'}`}>
                {selected.direction === 'in' ? '+' : '−'}{rupees(selected.amount)}
              </p>
            </Card>

            <dl className="divide-y divide-line text-[1rem]">
              <div className="flex justify-between gap-4 py-2.5">
                <dt className="text-ink-soft">{tt('Tareekh')}</dt>
                <dd className="font-semibold text-ink">{dateLine(selected.day).show}</dd>
              </div>
              <div className="flex justify-between gap-4 py-2.5">
                <dt className="text-ink-soft">{tt('Kisne likha')}</dt>
                <dd className="font-semibold text-ink">{me.name}</dd>
              </div>
              <div className="flex items-center justify-between gap-4 py-2.5">
                <dt className="text-ink-soft">{tt('Sthiti')}</dt>
                <dd><SyncBadge state="sent" /></dd>
              </div>
            </dl>

          </div>
        </div>
      )}

      {out && <ErrorNote>{error}</ErrorNote>}
    </PhoneFrame>
  )
}
