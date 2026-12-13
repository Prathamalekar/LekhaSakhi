// My goals (section 5 & section 11.2): each goal as a filling gullak from her voluntary savings,
// what to put in per meeting, and target date. Drafted and read back before her "haan".
import { PiggyBank, Plus, Volume2, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { PhoneFrame } from '../../components/PhoneFrame'
import { EmptyState, ErrorState, LoadingState } from '../../components/States'
import { Badge, Button, Card, ErrorNote, Field, inputClass, rupees } from '../../components/ui'
import * as planner from '../../store/planner'
import type { Goal, Line, Me } from '../../store/types'
import { shown } from '../../store/types'
import { say } from '../../voice/readback'
import { askSakhi } from '../../voice/sakhiBus'
import type { Listener, Speaker } from '../../voice/types'
import { HaanCard } from './HaanCard'
import { t as tt } from '../../i18n'

const GOAL_KIND_LABEL: Record<string, string> = {
  education: 'Bachchon ki padhai',
  house: 'Ghar',
  animal: 'Pashu',
  emergency: 'Achanak zaroorat',
  scheme_premium: 'Yojana ki kisht',
  sip: 'SIP',
  business: 'Dhandha',
  health: 'Ilaaj',
  wedding: 'Shaadi',
  other: 'Aur kuch',
}

const STATUS: Record<string, [string, 'green' | 'amber' | 'primary']> = {
  on_track: ['Sahi raah par', 'primary'],
  behind: ['Peechhe hai', 'amber'],
  reached: ['Poora hua', 'green'],
}

function inYears(years: number): string {
  const d = new Date()
  d.setFullYear(d.getFullYear() + years)
  return d.toISOString().slice(0, 10)
}

export function Goals({ me, speaker, listener, onBack }: {
  me: Me
  speaker: Speaker
  listener: Listener | null
  onBack: () => void
}) {
  const [goals, setGoals] = useState<Goal[] | null>(null)
  const [kinds, setKinds] = useState<string[]>(Object.keys(GOAL_KIND_LABEL))
  const [loading, setLoading] = useState(Boolean(me.member_id))
  const [adding, setAdding] = useState(false)
  const [draft, setDraft] = useState({ kind: 'education', amount: '', years: '3', title: '' })
  const [asking, setAsking] = useState<{ id: string; line: Line } | null>(null)
  const [error, setError] = useState<string | null>(null)

  const [version, setVersion] = useState(0)
  const load = () => setVersion((v) => v + 1)

  useEffect(() => {
    let alive = true
    if (me.member_id) {
      planner.goals(me.member_id).then(
        (out) => { if (alive) { setGoals(out.goals); setKinds(out.kinds); setLoading(false) } },
        (e) => { if (alive) { setError(shown(e)); setLoading(false) } },
      )
    }
    return () => { alive = false }
  }, [me.member_id, version])

  async function readBack() {
    const amount = Number(draft.amount)
    if (!me.member_id || !Number.isInteger(amount) || amount <= 0) return
    setError(null)
    try {
      const r = await planner.draftGoal(me.member_id, {
        kind: draft.kind,
        amount,
        target_date: inYears(Number(draft.years)),
        title: draft.title.trim() || GOAL_KIND_LABEL[draft.kind],
      })
      setAsking({ id: r.goal_id, line: r.line })
    } catch (err) {
      setError(shown(err))
    }
  }

  async function answer(said: { text?: string; decision?: 'yes' | 'no' }) {
    if (!asking) return
    const r = await planner.answerGoal(asking.id, said)
    speaker.cancel()
    void speaker.speak(r.line)
    if (r.result !== 'unclear') {
      setAsking(null)
      setAdding(false)
      setDraft({ ...draft, amount: '', title: '' })
      load()
    }
  }

  async function editGoal() {
    if (!asking) return
    await planner.answerGoal(asking.id, { decision: 'no' })
    setAsking(null)
    setAdding(true)
  }

  return (
    <PhoneFrame
      title={tt('Mere lakshya')}
      who={me.name}
      online={null}
      speaker={speaker}
      help={say('me_help_goals')}
      onBack={onBack}
      onMic={() => askSakhi(true)}
      action={{ label: tt('Naya lakshya'), icon: Plus, onClick: () => setAdding(true) }}
    >
      {loading && <LoadingState label={tt('Aapke lakshya load ho rahe hain…')} />}
      {!loading && error && !goals && (
        <ErrorState message={error} onRetry={() => { setError(null); setLoading(true); load() }} />
      )}

      {!loading && goals?.length === 0 && !adding && (
        <EmptyState
          icon={PiggyBank}
          title={tt('Abhi koi lakshya nahi')}
          message={say('sakhi_no_goals').show}
          line={say('sakhi_no_goals')}
          speaker={speaker}
          action={<Button icon={Plus} onClick={() => setAdding(true)}>{tt('Pehla lakshya banaiye')}</Button>}
        />
      )}

      {goals?.map((g) => {
        const filled = g.amount ? Math.min(100, Math.round((g.saved / g.amount) * 100)) : 0
        const [statusLabel, statusTone] = STATUS[g.status] ?? [g.status, 'primary' as const]
        return (
          <button
            key={g.goal_id}
            type="button"
            aria-label={g.line.speak}
            onClick={() => { speaker.cancel(); void speaker.speak(g.line) }}
            className="space-y-3 rounded-[1.125rem] border border-line bg-surface p-5 text-left shadow-[var(--shadow-card)] transition hover:border-primary/40"
          >
            <div className="flex items-start gap-3">
              <span className="flex size-11 shrink-0 items-center justify-center rounded-2xl bg-sage text-primary">
                <PiggyBank className="size-6" aria-hidden />
              </span>
              <div className="min-w-0 flex-1">
                <p className="truncate text-[1.125rem] font-semibold text-ink">{g.title}</p>
                <p className="text-[0.875rem] text-ink-soft">{GOAL_KIND_LABEL[g.kind] ?? g.kind} · {g.target_date} {tt('tak')}</p>
              </div>
              <Badge tone={statusTone}>{tt(statusLabel)}</Badge>
            </div>
            <div className="h-3.5 overflow-hidden rounded-full border border-line bg-ivory" role="progressbar" aria-valuenow={filled} aria-valuemin={0} aria-valuemax={100}>
              <div className="h-full rounded-full bg-primary transition-all duration-300" style={{ width: `${filled}%` }} />
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2 text-[0.9375rem] tabular-nums">
              <span className="font-semibold text-ink">{rupees(g.saved)} / {rupees(g.amount)}</span>
              <span className="inline-flex items-center gap-1 text-ink-soft">
                {tt('Har baithak')} {rupees(g.per_meeting)}
                <Volume2 className="size-4 text-primary" aria-hidden />
              </span>
            </div>
          </button>
        )
      })}

      {adding && !asking && (
        <Card className="space-y-4 animate-fade-up border-primary/30">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-[1.25rem] font-semibold text-ink">{tt('Naya lakshya')}</h2>
            <button
              type="button"
              onClick={() => setAdding(false)}
              className="inline-flex min-h-10 items-center gap-1 rounded-xl px-2.5 text-[0.9375rem] font-semibold text-ink-soft hover:bg-sage/40"
            >
              <X className="size-4" aria-hidden /> {tt('Band')}
            </button>
          </div>
          <Field label={tt('Kis cheez ke liye')}>
            <select value={draft.kind} onChange={(e) => setDraft({ ...draft, kind: e.target.value })} className={inputClass}>
              {kinds.map((k) => <option key={k} value={k}>{GOAL_KIND_LABEL[k] ?? k}</option>)}
            </select>
          </Field>
          <Field label={tt('Kitne rupaye (₹)')}>
            <input
              inputMode="numeric"
              value={draft.amount}
              onChange={(e) => setDraft({ ...draft, amount: e.target.value.replace(/\D/g, '') })}
              placeholder="0"
              className={`${inputClass} text-[1.25rem] font-bold tabular-nums`}
            />
          </Field>
          <Field label={tt('Kitne saal mein')}>
            <select value={draft.years} onChange={(e) => setDraft({ ...draft, years: e.target.value })} className={inputClass}>
              {[1, 2, 3, 5, 10].map((y) => <option key={y} value={y}>{y} {tt('saal')}</option>)}
            </select>
          </Field>
          <Field label={tt('Naam (agar alag rakhna ho)')}>
            <input value={draft.title} onChange={(e) => setDraft({ ...draft, title: e.target.value })} className={inputClass} placeholder={tt('Jaise: Beti ki padhai')} />
          </Field>
          <div className="flex flex-wrap gap-2.5">
            <Button className="flex-1" icon={Volume2} onClick={() => void readBack()} disabled={!draft.amount}>
              {tt('Padh kar sunaiye')}
            </Button>
            <Button kind="ghost" onClick={() => setAdding(false)}>{tt('Band karein')}</Button>
          </div>
        </Card>
      )}

      {asking && <HaanCard line={asking.line} speaker={speaker} listener={listener} onAnswer={answer} onEdit={editGoal} />}

      {goals && <ErrorNote>{error}</ErrorNote>}
    </PhoneFrame>
  )
}
