// Schemes for me (section 11.2): government schemes she may be able to join, from what she has
// shared, each with its cost, its deadline, the papers and where to go. "You may be eligible; the
// bank or office decides." A scheme file a person has not yet checked says so.
import { CalendarClock, Landmark } from 'lucide-react'
import { useEffect, useState } from 'react'
import { PhoneFrame } from '../../components/PhoneFrame'
import { ErrorNote, rupees } from '../../components/ui'
import * as planner from '../../store/planner'
import type { Me, MySchemes, SchemeMatch } from '../../store/types'
import { shown } from '../../store/types'
import { say } from '../../voice/readback'
import { askSakhi } from '../../voice/sakhiBus'
import type { Speaker } from '../../voice/types'

const EVERY: Record<string, string> = { year: 'har saal', month: 'har mahine', once: 'ek baar' }
const WHERE: Record<string, string> = { bank_branch: 'Bank shaakha', bank_mitra: 'Bank Sakhi / BC', post_office: 'Daakghar' }
const PAPER: Record<string, string> = {
  bank_passbook: 'Bank passbook', aadhaar_card: 'Aadhaar card', nominee_name: 'Nominee ka naam', mobile_number: 'Mobile number',
  daughter_birth_certificate: 'Beti ka janm praman patra', address_proof: 'Pate ka praman', photos: 'Photo', pan_card: 'PAN card',
}

function cost(s: SchemeMatch): string {
  const chart = Object.entries(s.contribution_at_her_age)
  if (chart.length) return chart.map(([pension, monthly]) => `${rupees(monthly)} ${EVERY.month} (pension ${rupees(Number(pension))})`).join(' ya ')
  return s.amount === null ? '' : `${rupees(s.amount)} ${EVERY[s.every] ?? ''}${s.at_most_per_year ? ` (zyada se zyada ${rupees(s.at_most_per_year)} saal mein)` : ''}`
}

export function Schemes({ me, speaker, onBack }: { me: Me; speaker: Speaker; onBack: () => void }) {
  const [daughter, setDaughter] = useState<boolean | null>(null)
  const [out, setOut] = useState<MySchemes | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let alive = true
    if (me.member_id) planner.mySchemes(me.member_id, daughter).then((o) => { if (alive) setOut(o) }, (e) => { if (alive) setError(shown(e)) })
    return () => { alive = false }
  }, [me.member_id, daughter])

  async function want(s: SchemeMatch) {
    if (!me.member_id) return
    try {
      const r = await planner.recordEnrolment(me.member_id, s.id, 'interested')
      speaker.cancel()
      void speaker.speak(r.line)
      setOut(await planner.mySchemes(me.member_id, daughter))
    } catch (err) {
      setError(shown(err))
    }
  }

  return (
    <PhoneFrame title="Meri yojanaayein" who={me.name} online={null} speaker={speaker} help={say('me_help_schemes')} onBack={onBack}
      onMic={() => askSakhi(true)}>
      <div className="space-y-2 rounded-2xl bg-white p-4 shadow-sm ring-1 ring-stone-200">
        <p>Kya aapki 10 saal se chhoti beti hai?</p>
        <div className="grid grid-cols-2 gap-2">
          {([true, false] as const).map((v) => (
            <button key={String(v)} type="button" onClick={() => setDaughter(v)}
              className={`min-h-12 rounded-xl ring-1 ${daughter === v ? 'bg-emerald-700 text-white ring-emerald-700' : 'bg-white ring-stone-300'}`}>
              {v ? 'Haan' : 'Nahi'}
            </button>
          ))}
        </div>
      </div>
      {out && out.calendar.length > 0 && (
        <div className="space-y-1 rounded-2xl bg-sky-50 p-4 ring-1 ring-sky-200">
          <p className="flex items-center gap-2 font-bold"><CalendarClock className="size-5" aria-hidden /> Paise kab taiyaar rakhne hain</p>
          {out.calendar.map((d) => <p key={d.scheme}>{d.scheme.toUpperCase()}: {d.amount !== null ? rupees(d.amount) : ''} {d.on ? `${d.on} se pehle` : EVERY[d.every]}</p>)}
        </div>
      )}
      {out?.schemes.map((s) => (
        <div key={s.id} className="space-y-2 rounded-2xl bg-white p-4 shadow-sm ring-1 ring-stone-200">
          <div className="flex items-start gap-3">
            <Landmark className="mt-1 size-7 text-emerald-700" aria-hidden />
            <div className="min-w-0 flex-1">
              <p lang="hi" className="text-xl font-bold">{s.name_hi}</p>
              <p className="text-stone-500">{s.name}</p>
            </div>
            <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-sm text-emerald-800">
              {s.status === 'joined' ? 'Jud chuki' : s.status === 'may' ? 'Shaayad jud sakti hain' : 'Poochhna hai'}
            </span>
          </div>
          <p>{s.benefit}</p>
          {cost(s) && <p className="font-semibold">{cost(s)}</p>}
          <p className="text-stone-600">Kaagaz: {s.documents.map((d) => PAPER[d] ?? d).join(', ')}</p>
          <p className="text-stone-600">Kahan: {s.where_to_apply.map((w) => WHERE[w] ?? w).join(', ')}</p>
          {!s.checked && <p className="text-sm text-amber-800">Yeh jaankaari abhi kisi ne sarkari page se nahi milaayi: bank ya daftar se pakka kijiye.</p>}
          {s.status !== 'joined' && out.enrolled[s.id] !== 'interested' && (
            <button type="button" onClick={() => void want(s)} className="min-h-12 w-full rounded-xl bg-emerald-700 text-white">Main judna chahti hoon</button>
          )}
          {out.enrolled[s.id] === 'interested' && <p className="text-emerald-800">Likh liya: CRP ya Bank Sakhi aapki madad karengi.</p>}
        </div>
      ))}
      <ErrorNote>{error}</ErrorNote>
    </PhoneFrame>
  )
}
