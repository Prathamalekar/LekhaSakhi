// My goals (section 11.2): each goal as a gullak filling from her voluntary savings, what to put in at
// each meeting, and the date. A new goal is read back by the server and kept only after her "haan".
// She can also just tell Sakhi: "beti ki padhai ke liye paanch saal mein pachaas hazaar".
import { PiggyBank, Plus } from 'lucide-react'
import { useEffect, useState } from 'react'
import { PhoneFrame } from '../../components/PhoneFrame'
import { Button, ErrorNote, inputClass, rupees } from '../../components/ui'
import * as planner from '../../store/planner'
import type { Goal, Line, Me } from '../../store/types'
import { shown } from '../../store/types'
import { say } from '../../voice/readback'
import { askSakhi } from '../../voice/sakhiBus'
import type { Listener, Speaker } from '../../voice/types'
import { HaanCard } from './HaanCard'

const GOAL_KIND_LABEL: Record<string, string> = {
  education: 'Bachchon ki padhai', house: 'Ghar', animal: 'Pashu', emergency: 'Achanak zaroorat',
  scheme_premium: 'Yojana ki kisht', sip: 'SIP', business: 'Dhandha', health: 'Ilaaj', wedding: 'Shaadi', other: 'Aur kuch',
}

const STATUS: Record<string, string> = { on_track: 'Sahi raah par', behind: 'Peechhe hai', reached: 'Poora hua' }

function inYears(years: number): string {
  const d = new Date()
  d.setFullYear(d.getFullYear() + years)
  return d.toISOString().slice(0, 10)
}

export function Goals({ me, speaker, listener, onBack }: { me: Me; speaker: Speaker; listener: Listener | null; onBack: () => void }) {
  const [goals, setGoals] = useState<Goal[] | null>(null)
  const [kinds, setKinds] = useState<string[]>(Object.keys(GOAL_KIND_LABEL))
  const [adding, setAdding] = useState(false)
  const [draft, setDraft] = useState({ kind: 'education', amount: '', years: '3', title: '' })
  const [asking, setAsking] = useState<{ id: string; line: Line } | null>(null)
  const [error, setError] = useState<string | null>(null)

  const [version, setVersion] = useState(0)
  const load = () => setVersion((v) => v + 1)

  useEffect(() => {
    let alive = true
    if (me.member_id) planner.goals(me.member_id).then((o) => { if (alive) ((out) => { setGoals(out.goals); setKinds(out.kinds) })(o) }, (e) => { if (alive) setError(shown(e)) })
    return () => { alive = false }
  }, [me.member_id, version])

  async function readBack() {
    const amount = Number(draft.amount)
    if (!me.member_id || !Number.isInteger(amount) || amount <= 0) return
    setError(null)
    try {
      const r = await planner.draftGoal(me.member_id, { kind: draft.kind, amount, target_date: inYears(Number(draft.years)),
        title: draft.title.trim() || GOAL_KIND_LABEL[draft.kind] })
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

  return (
    <PhoneFrame title="Mere lakshya" who={me.name} online={null} speaker={speaker} help={say('me_help_goals')} onBack={onBack}
      onMic={() => askSakhi(true)} action={{ label: 'Naya lakshya', icon: Plus, onClick: () => setAdding(true) }}>
      {goals?.length === 0 && !adding && <p className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-stone-200">{say('sakhi_no_goals').show}</p>}
      {goals?.map((g) => {
        const filled = g.amount ? Math.min(100, Math.round((g.saved / g.amount) * 100)) : 0
        return (
          <button key={g.goal_id} type="button" onClick={() => { speaker.cancel(); void speaker.speak(g.line) }}
            className="space-y-2 rounded-2xl bg-white p-4 text-left shadow-sm ring-1 ring-stone-200">
            <div className="flex items-center gap-3">
              <PiggyBank className="size-8 text-emerald-700" aria-hidden />
              <div className="min-w-0 flex-1">
                <p className="truncate text-xl font-bold">{g.title}</p>
                <p className="text-stone-500">{GOAL_KIND_LABEL[g.kind] ?? g.kind} · {g.target_date} tak</p>
              </div>
              <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-sm text-emerald-800">{STATUS[g.status] ?? g.status}</span>
            </div>
            <div className="h-4 overflow-hidden rounded-full bg-stone-100" role="progressbar" aria-valuenow={filled} aria-valuemin={0} aria-valuemax={100}>
              <div className="h-full rounded-full bg-emerald-600" style={{ width: `${filled}%` }} />
            </div>
            <p className="tabular-nums">{rupees(g.saved)} / {rupees(g.amount)} · har baithak <b>{rupees(g.per_meeting)}</b></p>
          </button>
        )
      })}
      {adding && !asking && (
        <div className="space-y-3 rounded-2xl bg-white p-4 shadow-sm ring-1 ring-stone-200">
          <label className="block">Kis liye
            <select value={draft.kind} onChange={(e) => setDraft({ ...draft, kind: e.target.value })} className={inputClass}>
              {kinds.map((k) => <option key={k} value={k}>{GOAL_KIND_LABEL[k] ?? k}</option>)}
            </select>
          </label>
          <label className="block">Naam (jaise "beti ki padhai")
            <input value={draft.title} onChange={(e) => setDraft({ ...draft, title: e.target.value })} className={inputClass} />
          </label>
          <label className="block">Kitne rupaye
            <input inputMode="numeric" value={draft.amount} onChange={(e) => setDraft({ ...draft, amount: e.target.value.replace(/\D/g, '') })} className={inputClass} />
          </label>
          <label className="block">Kitne saal mein
            <select value={draft.years} onChange={(e) => setDraft({ ...draft, years: e.target.value })} className={inputClass}>
              {[1, 2, 3, 4, 5, 7, 10, 15].map((y) => <option key={y} value={y}>{y} saal</option>)}
            </select>
          </label>
          <Button onClick={() => void readBack()} disabled={!draft.amount}>Padh kar sunaiye</Button>
        </div>
      )}
      {asking && <HaanCard line={asking.line} speaker={speaker} listener={listener} onAnswer={answer} />}
      <ErrorNote>{error}</ErrorNote>
    </PhoneFrame>
  )
}
