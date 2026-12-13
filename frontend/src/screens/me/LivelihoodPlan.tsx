// Her plan to grow her work (livelihoods.livelihood_plan), on her Income screen. She says what she
// wants ("do aur bakriyan, pandrah hazaar lagenge"); the server drafts a few steps (Gemini, checked
// by fixed rules, or the checked template), adds the loan her bylaws allow and insurance she has not
// joined, and reads it back. It is kept only after her "haan"; nothing is applied for. Also her
// diary as Aajeevika's file (CSV), with her consent to share with LokOS.
import { FileDown, Mic, Sprout, Volume2, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Badge, Button, Card, ErrorNote, Field, inputClass, rupees } from '../../components/ui'
import { claimLocalMic } from '../../design/sakhiUi'
import { wordsOf } from '../../flow/messages'
import * as diary from '../../store/livelihoods'
import type { Activity, Id, Line, Plan } from '../../store/types'
import { shown } from '../../store/types'
import type { Listener, Speaker } from '../../voice/types'
import { HaanCard } from './HaanCard'
import { t as tt } from '../../i18n'

const EMPTY = { work: '', wish: '', amount: '' }

export function LivelihoodPlan({ memberId, activities, kinds, names, speaker, listener }: {
  memberId: Id
  activities: Activity[]
  kinds: string[]
  names: (kind: string) => string
  speaker: Speaker
  listener: Listener | null
}) {
  const [plans, setPlans] = useState<Plan[]>([])
  const [form, setForm] = useState<typeof EMPTY | null>(null)
  const [asking, setAsking] = useState<{ id: Id; line: Line } | null>(null)
  const [listening, setListening] = useState(false)
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [version, setVersion] = useState(0)

  useEffect(() => {
    let alive = true
    diary.plans(memberId).then((p) => { if (alive) setPlans(p) }, (e) => { if (alive) setError(shown(e)) })
    return () => { alive = false }
  }, [memberId, version])

  // "activity:<id>" for one of her activities, "kind:<kind>" for work she has not added yet
  const works: [string, string][] = [
    ...activities.map((a): [string, string] => [`activity:${a.id}`, a.name || names(a.kind)]),
    ...kinds.filter((k) => !activities.some((a) => a.kind === k)).map((k): [string, string] => [`kind:${k}`, names(k)]),
  ]

  async function hearWish() {
    if (!listener || !form) return
    const release = claimLocalMic()
    speaker.cancel()
    setListening(true)
    try {
      const said = await listener.listen({ timeoutMs: 10000 })
      if (said.kind === 'heard') setForm({ ...form, wish: wordsOf(said.alternatives) })
    } finally {
      setListening(false)
      release()
    }
  }

  async function draft() {
    if (!form || !form.work || !form.wish.trim()) return
    const [how, value] = form.work.split(':')
    setBusy(true)
    setError(null)
    setNote(null)
    try {
      const amount = form.amount ? Number(form.amount) : null
      const r = await diary.draftPlan(memberId, {
        activity_id: how === 'activity' ? value : null,
        kind: how === 'kind' ? value : null,
        wish: form.wish.trim(),
        amount_needed: amount,
      })
      setAsking({ id: r.plan_id, line: r.line })
    } catch (err) {
      setError(shown(err))
    } finally {
      setBusy(false)
    }
  }

  async function answer(said: { text?: string; decision?: 'yes' | 'no' }) {
    if (!asking) return
    const r = await diary.answerPlan(asking.id, said)
    speaker.cancel()
    void speaker.speak(r.line)
    if (r.result !== 'unclear') {
      setAsking(null)
      setNote(r.line.show)
      if (r.result === 'kept') setForm(null)
      setVersion((v) => v + 1)
    }
  }

  async function aajeevika() {
    setError(null)
    try {
      await diary.keepFile(await diary.aajeevikaCsv(memberId), 'aajeevika-diary.csv')
    } catch (err) {
      setError(shown(err))
    }
  }

  return (
    <Card className="space-y-3.5">
      <div className="flex items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 text-[1.125rem] font-semibold text-ink">
          <Sprout className="size-5 text-primary" aria-hidden />
          {tt('Kaam badhane ki yojana')}
        </h2>
        {!form && !asking && (
          <Button kind="secondary" className="min-h-10 px-3" onClick={() => { setNote(null); setForm(EMPTY) }}>{tt('Nayi yojana')}</Button>
        )}
      </div>

      {plans.length === 0 && !form && !asking && (
        <p className="text-[0.9375rem] text-ink-soft">
          {tt('Bataiye aap apna kaam kaise badhana chahti hain. Sakhi kuch kadam sujhayegi; aap “haan” kahengi tabhi rakhi jaayegi.')}
        </p>
      )}

      {plans.map((p) => (
        <div key={p.plan_id} className="space-y-2 rounded-2xl border border-line bg-ivory p-3.5">
          <div className="flex items-start justify-between gap-2">
            <div className="min-w-0">
              <p className="font-semibold text-ink">{names(p.kind)}</p>
              <p className="text-[0.9375rem] text-ink-soft">“{tt(p.wish)}”</p>
            </div>
            <Button kind="ghost" icon={Volume2} className="min-h-10 shrink-0 px-3" ariaLabel={p.line.speak}
              onClick={() => { speaker.cancel(); void speaker.speak(p.line) }}>
              {tt('Suniye')}
            </Button>
          </div>
          <ol className="list-decimal space-y-1 pl-5 text-[0.9375rem] text-ink">
            {p.steps.map((s, i) => <li key={i}>{s.show}</li>)}
          </ol>
          <div className="flex flex-wrap gap-2">
            {p.amount_needed > 0 && <Badge tone="amber">{tt('Chahiye')} {rupees(p.amount_needed)}</Badge>}
            {p.loan_limit ? <Badge tone="green">{tt('Samooh se loan')} {rupees(p.loan_limit)} {tt('tak')}</Badge> : null}
            {p.schemes.length > 0 && <Badge tone="sky">{tt('Bima:')} {p.schemes.length} {tt('yojana')}</Badge>}
            {p.source === 'template' && <Badge>{tt('Jaanchi hui salah')}</Badge>}
          </div>
        </div>
      ))}

      {form && !asking && (
        <div className="space-y-3 rounded-2xl border border-primary/35 p-3.5">
          <div className="flex items-center justify-between gap-2">
            <p className="font-semibold text-ink">{tt('Nayi yojana')}</p>
            <Button kind="ghost" icon={X} className="min-h-10 px-3" onClick={() => setForm(null)}>{tt('Band')}</Button>
          </div>
          <Field label={tt('Kaun sa kaam')}>
            <select value={form.work} onChange={(e) => setForm({ ...form, work: e.target.value })} className={inputClass}>
              <option value="">{tt('Chuniye…')}</option>
              {works.map(([v, label]) => <option key={v} value={v}>{tt(label)}</option>)}
            </select>
          </Field>
          <Field label={tt('Kya karna chahti hain')}>
            <textarea value={form.wish} rows={2} maxLength={300} onChange={(e) => setForm({ ...form, wish: e.target.value })}
              placeholder={tt('Jaise: do aur bakriyan lena chahti hoon')} className={inputClass} />
          </Field>
          {listener && (
            <Button kind="secondary" icon={Mic} className="w-full" disabled={listening} onClick={() => void hearWish()}>
              {listening ? tt('Sun rahi hoon…') : tt('Bolkar bataiye')}
            </Button>
          )}
          <Field label={tt('Kitna paisa lagega (₹, agar pata ho)')}>
            <input inputMode="numeric" value={form.amount} placeholder="0"
              onChange={(e) => setForm({ ...form, amount: e.target.value.replace(/\D/g, '') })}
              className={`${inputClass} tabular-nums`} />
          </Field>
          <Button icon={Volume2} className="w-full" disabled={busy || !form.work || !form.wish.trim()} onClick={() => void draft()}>
            {busy ? tt('Yojana ban rahi hai…') : tt('Yojana banakar sunaiye')}
          </Button>
        </div>
      )}

      {asking && (
        <HaanCard line={asking.line} speaker={speaker} listener={listener} onAnswer={answer}
          onEdit={async () => { await diary.answerPlan(asking.id, { decision: 'no' }); setAsking(null) }} />
      )}

      {note && <p className="rounded-xl bg-in-soft px-3 py-2 text-[0.9375rem] font-medium text-in">{note}</p>}

      <Button kind="ghost" icon={FileDown} className="w-full" onClick={() => void aajeevika()}>
        {tt('Aajeevika ke liye diary ki file')}
      </Button>
      <ErrorNote>{error}</ErrorNote>
    </Card>
  )
}
