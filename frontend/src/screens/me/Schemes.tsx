// Schemes for me (section 5 & section 11.2): government schemes she may qualify for,
// with cost, deadline, required papers, and where to apply.
import { CalendarClock, CheckCircle2, ExternalLink, Landmark, MapPin, TriangleAlert } from 'lucide-react'
import { useEffect, useState } from 'react'
import { PhoneFrame } from '../../components/PhoneFrame'
import { EmptyState, ErrorState, LoadingState } from '../../components/States'
import { Badge, Button, Card, ErrorNote, rupees } from '../../components/ui'
import * as planner from '../../store/planner'
import type { Me, MySchemes, SchemeMatch } from '../../store/types'
import { shown } from '../../store/types'
import { say } from '../../voice/readback'
import { askSakhi } from '../../voice/sakhiBus'
import type { Speaker } from '../../voice/types'
import { t as tt } from '../../i18n'

const EVERY: Record<string, string> = { year: 'har saal', month: 'har mahine', once: 'ek baar' }
const WHERE: Record<string, string> = { bank_branch: 'Bank shaakha', bank_mitra: 'Bank Sakhi / BC', post_office: 'Daakghar' }
const PAPER: Record<string, string> = {
  bank_passbook: 'Bank passbook',
  aadhaar_card: 'Aadhaar card',
  nominee_name: 'Nominee ka naam',
  mobile_number: 'Mobile number',
  daughter_birth_certificate: 'Beti ka janm praman patra',
  address_proof: 'Pate ka praman',
  photos: 'Photo',
  pan_card: 'PAN card',
}

function cost(s: SchemeMatch): string {
  const chart = Object.entries(s.contribution_at_her_age)
  if (chart.length) {
    return chart.map(([pension, monthly]) => `${rupees(monthly)} ${EVERY.month} (pension ${rupees(Number(pension))})`).join(' ya ')
  }
  return s.amount === null
    ? ''
    : `${rupees(s.amount)} ${EVERY[s.every] ?? ''}${s.at_most_per_year ? ` (zyada se zyada ${rupees(s.at_most_per_year)} saal mein)` : ''}`
}

export function Schemes({ me, speaker, onBack }: { me: Me; speaker: Speaker; onBack: () => void }) {
  const [daughter, setDaughter] = useState<boolean | null>(null)
  const [out, setOut] = useState<MySchemes | null>(null)
  const [loading, setLoading] = useState(Boolean(me.member_id))
  const [error, setError] = useState<string | null>(null)
  const [reloadKey, setReloadKey] = useState(0)

  useEffect(() => {
    let alive = true
    if (me.member_id) {
      planner.mySchemes(me.member_id, daughter).then(
        (o) => { if (alive) { setOut(o); setLoading(false) } },
        (e) => { if (alive) { setError(shown(e)); setLoading(false) } },
      )
    }
    return () => { alive = false }
  }, [me.member_id, daughter, reloadKey])

  async function where(s: SchemeMatch) {
    try {
      const r = await planner.referral(s.id)
      speaker.cancel()
      void speaker.speak(r.line)
    } catch (err) {
      setError(shown(err))
    }
  }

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
    <PhoneFrame
      title={tt('Meri yojanaayein')}
      who={me.name}
      online={null}
      speaker={speaker}
      help={say('me_help_schemes')}
      onBack={onBack}
      onMic={() => askSakhi(true)}
    >
      <Card className="space-y-3">
        <p className="text-[1rem] font-semibold text-ink">{tt('Kya aapki 10 saal se chhoti beti hai?')}</p>
        <div className="grid grid-cols-2 gap-2.5">
          {([true, false] as const).map((v) => (
            <button
              key={String(v)}
              type="button"
              aria-pressed={daughter === v}
              onClick={() => setDaughter(v)}
              className={`min-h-12 rounded-2xl border font-semibold transition ${
                daughter === v
                  ? 'border-primary bg-primary text-surface shadow-[var(--shadow-card)]'
                  : 'border-line bg-ivory text-ink hover:bg-sage/45'
              }`}
            >
              {v ? tt('Haan') : tt('Nahi')}
            </button>
          ))}
        </div>
      </Card>

      {loading && <LoadingState label={tt('Yojanaayein khoj rahe hain…')} />}
      {!loading && error && !out && (
        <ErrorState message={error} onRetry={() => { setError(null); setLoading(true); setReloadKey((k) => k + 1) }} />
      )}

      {out && out.calendar.length > 0 && (
        <Card className="space-y-2 border-primary/25 bg-sage/45">
          <p className="flex items-center gap-2 text-[1rem] font-semibold text-primary-deep">
            <CalendarClock className="size-5 shrink-0" aria-hidden />
            {tt('Paise kab taiyaar rakhne hain')}
          </p>
          <ul className="space-y-1 text-[0.9375rem] text-ink">
            {out.calendar.map((d) => (
              <li key={d.scheme}>
                <b>{d.scheme.toUpperCase()}:</b> {d.amount !== null ? rupees(d.amount) : ''}{' '}
                {d.on ? tt('{0} se pehle', d.on) : EVERY[d.every]}
              </li>
            ))}
          </ul>
        </Card>
      )}

      {!loading && out && out.schemes.length === 0 && (
        <EmptyState
          icon={Landmark}
          title={tt('Abhi koi yojana nahi mili')}
          message="Apne CRP ya Bank Sakhi se yojanaon ki jaankaari poochh sakti hain."
        />
      )}

      {out?.schemes.map((s) => (
        <Card key={s.id} className="space-y-3">
          <div className="flex items-start gap-3">
            <span className="flex size-11 shrink-0 items-center justify-center rounded-2xl bg-sage text-primary">
              <Landmark className="size-6" aria-hidden />
            </span>
            <div className="min-w-0 flex-1">
              <p lang="hi" className="text-[1.125rem] font-semibold text-ink leading-snug">{s.name_hi}</p>
              <p className="text-[0.875rem] text-ink-soft">{s.name}</p>
            </div>
            <Badge tone={s.status === 'joined' ? 'green' : s.status === 'may' ? 'primary' : 'amber'}>
              {s.status === 'joined' ? tt('Jud chuki') : s.status === 'may' ? tt('Shaayad jud sakti hain') : tt('Poochhna hai')}
            </Badge>
          </div>
          <p className="text-[1rem] text-ink">{s.benefit}</p>
          {cost(s) && <p className="text-[1rem] font-semibold text-primary-deep">{cost(s)}</p>}
          {s.kind === 'savings' && (
            <p className="text-[0.9375rem] text-ink-soft">
              {s.rate
                ? <>{tt('Byaaj')} <b className="text-ink">{(s.rate.tenths / 10).toFixed(1)}{tt('% saal')}</b> ({s.rate.from_date} {tt('se')} {s.rate.to_date} {tt('tak; sarkar har teen mahine tay karti hai)')}</>
                : tt('Byaaj sarkar har teen mahine tay karti hai: abhi ka byaaj bank ya daakghar se poochhiye.')}
            </p>
          )}
          <div className="space-y-1 rounded-xl bg-ivory p-3 text-[0.9375rem] text-ink-soft">
            <p><b className="text-ink">{tt('Kaagaz:')}</b> {s.documents.map((d) => PAPER[d] ?? d).join(', ')}</p>
            <p><b className="text-ink">{tt('Kahan:')}</b> {s.where_to_apply.map((w) => WHERE[w] ?? w).join(', ')}</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button kind="secondary" icon={MapPin} onClick={() => void where(s)}>{tt('Kahan jaaun? Suniye')}</Button>
            {s.source && (
              <a href={s.source} target="_blank" rel="noopener noreferrer"
                className="inline-flex min-h-11 items-center gap-1.5 rounded-2xl px-3 text-[0.9375rem] font-semibold text-primary hover:bg-sage/40">
                <ExternalLink className="size-4" aria-hidden /> {tt('Sarkari page')}
              </a>
            )}
          </div>
          {!s.checked && (
            <p className="flex items-start gap-2 rounded-xl bg-turmeric-soft px-3 py-2 text-[0.875rem] text-ink">
              <TriangleAlert className="mt-0.5 size-4 shrink-0" aria-hidden />
              <span>{tt('Yeh jaankaari abhi kisi ne sarkari page se nahi milaayi: bank ya daftar se pakka kijiye.')}</span>
            </p>
          )}
          {s.status !== 'joined' && out.enrolled[s.id] !== 'interested' && (
            <Button className="w-full" onClick={() => void want(s)}>{tt('Main judna chahti hoon')}</Button>
          )}
          {out.enrolled[s.id] === 'interested' && (
            <p className="flex items-center gap-2 rounded-xl bg-in-soft px-3.5 py-2.5 text-[0.9375rem] font-semibold text-in">
              <CheckCircle2 className="size-5 shrink-0" aria-hidden />
              <span>{tt('Likh liya: CRP ya Bank Sakhi aapki madad karengi.')}</span>
            </p>
          )}
        </Card>
      ))}

      {out && <ErrorNote>{error}</ErrorNote>}
    </PhoneFrame>
  )
}
