// My income (section 11.2): her own voice diary of income and costs, never the group's books; only
// she can see it. Each entry is read back and counts after her "haan". The Lakhpati Didi bar is an
// estimate from her own diary.
import { ArrowDownCircle, ArrowUpCircle, Plus } from 'lucide-react'
import { useEffect, useState } from 'react'
import { PhoneFrame } from '../../components/PhoneFrame'
import { Button, ErrorNote, inputClass, rupees } from '../../components/ui'
import * as diary from '../../store/livelihoods'
import type { Income as IncomeOut, Line, Me } from '../../store/types'
import { shown } from '../../store/types'
import { say } from '../../voice/readback'
import { askSakhi } from '../../voice/sakhiBus'
import type { Listener, Speaker } from '../../voice/types'
import { HaanCard } from './HaanCard'

const ACTIVITY: Record<string, string> = {
  farming: 'Kheti', dairy: 'Doodh', goats: 'Bakri', poultry: 'Murgi', fishery: 'Machhli', tailoring: 'Silai', shop: 'Dukaan',
  labour: 'Mazdoori', crafts: 'Hastkala', food: 'Khaana', services: 'Seva', other: 'Aur kuch',
}

export function Income({ me, speaker, listener, onBack }: { me: Me; speaker: Speaker; listener: Listener | null; onBack: () => void }) {
  const [out, setOut] = useState<IncomeOut | null>(null)
  const [adding, setAdding] = useState(false)
  const [draft, setDraft] = useState<{ direction: 'in' | 'out'; amount: string; note: string; activity: string }>({ direction: 'in', amount: '', note: '', activity: '' })
  const [newKind, setNewKind] = useState('')
  const [asking, setAsking] = useState<{ id: string; line: Line } | null>(null)
  const [error, setError] = useState<string | null>(null)

  const [version, setVersion] = useState(0)
  const load = () => setVersion((v) => v + 1)

  useEffect(() => {
    let alive = true
    if (me.member_id) diary.income(me.member_id).then((o) => { if (alive) (setOut)(o) }, (e) => { if (alive) setError(shown(e)) })
    return () => { alive = false }
  }, [me.member_id, version])

  async function readBack() {
    const amount = Number(draft.amount)
    if (!me.member_id || !Number.isInteger(amount) || amount <= 0) return
    setError(null)
    try {
      const r = await diary.logIncome(me.member_id, { direction: draft.direction, amount, note: draft.note.trim(),
        activity_id: draft.activity || null })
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
      setAsking(null)
      setAdding(false)
      setDraft({ ...draft, amount: '', note: '' })
      load()
    }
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
    <PhoneFrame title="Meri kamaai" who={me.name} online={null} speaker={speaker} help={say('me_help_income')} onBack={onBack}
      onMic={() => askSakhi(true)} action={{ label: 'Likhiye', icon: Plus, onClick: () => setAdding(true) }}>
      {out && (
        <button type="button" onClick={() => { speaker.cancel(); void speaker.speak(out.line) }}
          className="grid grid-cols-3 gap-2 rounded-2xl bg-white p-4 text-left shadow-sm ring-1 ring-stone-200">
          <span><span className="block text-stone-500">Kamaai</span><b className="text-2xl tabular-nums text-emerald-800">{rupees(out.income)}</b></span>
          <span><span className="block text-stone-500">Kharch</span><b className="text-2xl tabular-nums text-rose-800">{rupees(out.costs)}</b></span>
          <span><span className="block text-stone-500">Bacha</span><b className="text-2xl tabular-nums">{rupees(out.net)}</b></span>
        </button>
      )}
      {lakh && (
        <div className="space-y-2 rounded-2xl bg-white p-4 shadow-sm ring-1 ring-stone-200">
          <p className="font-bold">Lakhpati Didi ki or (andaaza)</p>
          <div className="h-4 overflow-hidden rounded-full bg-stone-100"><div className="h-full bg-amber-500" style={{ width: `${toMark}%` }} /></div>
          <p className="tabular-nums">Saal bhar ka andaaza {rupees(lakh.yearly_estimate)} / {rupees(lakh.mark)} · {lakh.seasons_recorded} / {lakh.seasons_needed} mausam</p>
        </div>
      )}
      {adding && !asking && (
        <div className="space-y-3 rounded-2xl bg-white p-4 shadow-sm ring-1 ring-stone-200">
          <div className="grid grid-cols-2 gap-2">
            {(['in', 'out'] as const).map((d) => (
              <button key={d} type="button" onClick={() => setDraft({ ...draft, direction: d })}
                className={`min-h-12 rounded-xl ring-1 ${draft.direction === d ? 'bg-emerald-700 text-white ring-emerald-700' : 'bg-white ring-stone-300'}`}>
                {d === 'in' ? 'Kamaai' : 'Kharch'}
              </button>
            ))}
          </div>
          <label className="block">Kitne rupaye
            <input inputMode="numeric" value={draft.amount} onChange={(e) => setDraft({ ...draft, amount: e.target.value.replace(/\D/g, '') })} className={inputClass} />
          </label>
          {out && out.activities.length > 0 && (
            <label className="block">Kis kaam se
              <select value={draft.activity} onChange={(e) => setDraft({ ...draft, activity: e.target.value })} className={inputClass}>
                <option value="">—</option>
                {out.activities.map((a) => <option key={a.id} value={a.id}>{names[a.id]}</option>)}
              </select>
            </label>
          )}
          <label className="block">Kya (jaise "doodh becha")
            <input value={draft.note} onChange={(e) => setDraft({ ...draft, note: e.target.value })} className={inputClass} />
          </label>
          <Button onClick={() => void readBack()} disabled={!draft.amount}>Padh kar sunaiye</Button>
        </div>
      )}
      {asking && <HaanCard line={asking.line} speaker={speaker} listener={listener} onAnswer={answer} />}
      <ul className="divide-y divide-stone-100 rounded-2xl bg-white shadow-sm ring-1 ring-stone-200">
        {out?.recent.map((r) => (
          <li key={r.id} className="flex items-center gap-3 px-4 py-3">
            {r.direction === 'in' ? <ArrowDownCircle className="size-6 text-emerald-700" aria-hidden /> : <ArrowUpCircle className="size-6 text-rose-700" aria-hidden />}
            <span className="min-w-0 flex-1 truncate">{r.note || (r.activity_id ? names[r.activity_id] : '')} <span className="text-stone-500">{r.day}</span></span>
            <b className="tabular-nums">{rupees(r.amount)}</b>
          </li>
        ))}
      </ul>
      <div className="flex gap-2">
        <select value={newKind} onChange={(e) => setNewKind(e.target.value)} className={inputClass} aria-label="Naya kaam">
          <option value="">Naya kaam jodiye…</option>
          {(out?.kinds ?? []).map((k) => <option key={k} value={k}>{ACTIVITY[k] ?? k}</option>)}
        </select>
        <Button kind="secondary" onClick={() => void addActivity()} disabled={!newKind}>Jodiye</Button>
      </div>
      <ErrorNote>{error}</ErrorNote>
    </PhoneFrame>
  )
}
