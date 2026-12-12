// The VO's or CLF's view, on an office bearer's own phone: each group under it in totals (never a
// member's name or balance), the alerts with what to do next, the seal inbox, and the community
// investment fund: an SHG's request is sent to the VO's office bearers to sign (Manzoori), or
// refused with a reason; a repayment is read back and counts after "haan".
import { AlertTriangle, BadgeCheck, HandCoins, Network, ShieldAlert } from 'lucide-react'
import { useEffect, useState } from 'react'
import { PhoneFrame } from '../../components/PhoneFrame'
import { Button, ErrorNote, inputClass, rupees } from '../../components/ui'
import * as fed from '../../store/federation'
import type { CifLoan, FederationDashboard, Line, Me, SealInbox } from '../../store/types'
import { shown } from '../../store/types'
import { say } from '../../voice/readback'
import { askSakhi } from '../../voice/sakhiBus'
import type { Listener, Speaker } from '../../voice/types'
import { HaanCard } from './HaanCard'

const CIF_STATUS: Record<string, string> = {
  requested: 'Maang aayi hai', proposed: 'Hastakshar baaki', active: 'Chalu', declined: 'Mana kiya', closed: 'Poora lauta',
}

function Card({ children }: { children: React.ReactNode }) {
  return <div className="space-y-2 rounded-2xl bg-white p-4 shadow-sm ring-1 ring-stone-200">{children}</div>
}

/** One CIF loan or request, and what the VO can do with it now. */
function CifRow({ loan, speaker, listener, onChanged, onSign }: {
  loan: CifLoan; speaker: Speaker; listener: Listener | null; onChanged: () => void; onSign: () => void
}) {
  const [rate, setRate] = useState('12')
  const [reason, setReason] = useState('')
  const [paid, setPaid] = useState({ principal: '', interest: '' })
  const [asking, setAsking] = useState<{ id: string; line: Line } | null>(null)
  const [error, setError] = useState<string | null>(null)

  const tell = (line: Line) => { speaker.cancel(); void speaker.speak(line) }

  async function run(work: () => Promise<{ line: Line }>) {
    setError(null)
    try {
      tell((await work()).line)
      onChanged()
    } catch (err) {
      setError(shown(err))
    }
  }

  async function readBack() {
    const principal = Number(paid.principal || 0)
    const interest = Number(paid.interest || 0)
    if (!Number.isInteger(principal) || !Number.isInteger(interest) || principal + interest <= 0) return
    setError(null)
    try {
      const r = await fed.collectCif(loan.cif_id, principal, interest)
      setAsking({ id: r.payment_id, line: r.line })
    } catch (err) {
      setError(shown(err))
    }
  }

  async function answer(said: { text?: string; decision?: 'yes' | 'no' }) {
    if (!asking) return
    const words = said.decision === 'yes' ? 'haan' : said.decision === 'no' ? 'nahi' : said.text ?? ''
    const r = await fed.answerCifPayment(asking.id, words)
    tell(r.line)
    if (r.status !== 'pending') {
      setAsking(null)
      setPaid({ principal: '', interest: '' })
      onChanged()
    }
  }

  return (
    <Card>
      <button type="button" onClick={() => tell(loan.line)} className="w-full space-y-1 text-left">
        <p className="flex items-center justify-between gap-2">
          <span className="text-lg font-bold">{loan.shg_name}</span>
          <span className="rounded-full bg-stone-100 px-3 py-1 text-sm">{CIF_STATUS[loan.status] ?? loan.status}</span>
        </p>
        <p className="text-2xl font-bold tabular-nums">{rupees(loan.amount)}
          <span className="ml-2 text-base font-normal text-stone-500">{loan.period_months} mahine</span></p>
        {loan.purpose && <p className="text-stone-600">{loan.purpose}</p>}
        {loan.status === 'active' && <p className="text-stone-600">Baaki: <b className="tabular-nums">{rupees(loan.outstanding)}</b></p>}
      </button>
      {loan.status === 'requested' && (
        <div className="space-y-2">
          <label className="block">Saalana byaaj (%)
            <input className={inputClass} inputMode="decimal" value={rate} onChange={(e) => setRate(e.target.value)} /></label>
          <Button onClick={() => void run(() => fed.approveCif(loan.cif_id, Number(rate)))}>Padadhikariyon ko bhejiye</Button>
          <label className="block">Mana karne ka kaaran
            <input className={inputClass} value={reason} onChange={(e) => setReason(e.target.value)} /></label>
          <Button kind="secondary" disabled={!reason.trim()} onClick={() => void run(() => fed.declineCif(loan.cif_id, reason))}>Mana kijiye</Button>
        </div>
      )}
      {loan.status === 'proposed' && <Button onClick={onSign}>Manzoori: hastakshar kijiye</Button>}
      {loan.status === 'active' && !asking && (
        <div className="grid grid-cols-2 gap-2">
          <label>Moondhan<input className={inputClass} inputMode="numeric" value={paid.principal}
            onChange={(e) => setPaid({ ...paid, principal: e.target.value.replace(/\D/g, '') })} /></label>
          <label>Byaaj<input className={inputClass} inputMode="numeric" value={paid.interest}
            onChange={(e) => setPaid({ ...paid, interest: e.target.value.replace(/\D/g, '') })} /></label>
          <Button className="col-span-2" icon={HandCoins} onClick={() => void readBack()}>Vaapsi likhiye</Button>
        </div>
      )}
      {asking && <HaanCard line={asking.line} speaker={speaker} listener={listener} onAnswer={answer} />}
      <ErrorNote>{error}</ErrorNote>
    </Card>
  )
}

export function Federation({ me, speaker, listener, onBack, onSign }: {
  me: Me; speaker: Speaker; listener: Listener | null; onBack?: () => void; onSign: () => void
}) {
  const places = me.federations ?? []
  const [chosen, setChosen] = useState(places[0]?.group_id ?? null)
  const [board, setBoard] = useState<FederationDashboard | null>(null)
  const [loans, setLoans] = useState<CifLoan[]>([])
  const [inbox, setInbox] = useState<SealInbox | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [version, setVersion] = useState(0)
  const reload = () => setVersion((v) => v + 1)
  const here = places.find((f) => f.group_id === chosen)

  useEffect(() => {
    if (!chosen) return
    let alive = true
    Promise.all([fed.dashboard(chosen), here?.kind === 'vo' ? fed.cifLoans(chosen) : Promise.resolve({ loans: [] }),
      here?.kind === 'vo' ? fed.seals(chosen) : Promise.resolve(null)])
      .then(([b, c, s]) => { if (alive) { setBoard(b); setLoans(c.loans); setInbox(s); setError(null) } },
        (e) => { if (alive) setError(shown(e)) })
    return () => { alive = false }
  }, [chosen, here?.kind, version])

  const tell = (line: Line) => { speaker.cancel(); void speaker.speak(line) }

  return (
    <PhoneFrame title={here?.name ?? 'Gram sangathan'} who={me.name} online={board ? true : null} speaker={speaker}
      help={say('me_help_federation')} onBack={onBack} onMic={() => askSakhi(true)}>
      {places.length > 1 && (
        <div className="flex flex-wrap gap-2">
          {places.map((f) => (
            <button key={f.group_id} type="button" onClick={() => setChosen(f.group_id)}
              className={`min-h-12 rounded-full px-4 ring-1 ${f.group_id === chosen ? 'bg-emerald-800 text-white' : 'bg-white ring-stone-300'}`}>
              {f.name}
            </button>
          ))}
        </div>
      )}
      {board && (
        <button type="button" onClick={() => tell(board.line)} className="grid grid-cols-2 gap-3 text-left">
          <span className="rounded-2xl bg-emerald-900 p-4 text-white">
            <span className="block text-emerald-100">{board.kind === 'clf' ? 'Gram sangathan' : 'Samooh'}</span>
            <span className="block text-4xl font-bold tabular-nums">{board.totals.groups}</span>
          </span>
          <span className="rounded-2xl bg-white p-4 ring-1 ring-stone-200">
            <span className="block text-stone-500">Kul bachat</span>
            <span className="block text-2xl font-bold tabular-nums">{rupees(board.totals.savings)}</span>
          </span>
          <span className="rounded-2xl bg-white p-4 ring-1 ring-stone-200">
            <span className="block text-stone-500">Sadasyon par karz</span>
            <span className="block text-2xl font-bold tabular-nums">{rupees(board.totals.loans_out)}</span>
          </span>
          <span className="rounded-2xl bg-white p-4 ring-1 ring-stone-200">
            <span className="block text-stone-500">Bakaaya</span>
            <span className="block text-2xl font-bold tabular-nums">{rupees(board.totals.overdue)}</span>
          </span>
        </button>
      )}
      {board && board.alerts.length > 0 && (
        <Card>
          <p className="flex items-center gap-2 text-lg font-bold text-amber-800"><AlertTriangle className="size-6" aria-hidden /> Chetaavniyaan</p>
          <ul className="divide-y divide-stone-100">
            {board.alerts.map((a) => (
              <li key={`${a.group_id}-${a.rule}`}>
                <button type="button" onClick={() => tell(a.line)} className="min-h-12 w-full py-2 text-left">{a.line.show}</button>
              </li>
            ))}
          </ul>
        </Card>
      )}
      {board?.groups.map((g) => (
        <Card key={g.group_id}>
          <p className="flex items-center gap-2 text-lg font-bold"><Network className="size-5 text-emerald-700" aria-hidden /> {g.name}</p>
          <dl className="grid grid-cols-2 gap-x-3 gap-y-1 text-stone-700">
            <dt>Sadasya</dt><dd className="text-right tabular-nums">{g.members}</dd>
            <dt>Bachat</dt><dd className="text-right tabular-nums">{rupees(g.savings)}</dd>
            <dt>Karz baaki</dt><dd className="text-right tabular-nums">{rupees(g.loans_out)}</dd>
            <dt>Der se chukaane wale</dt><dd className="text-right tabular-nums">{g.late_borrowers}</dd>
            <dt>Pichhli baithak</dt><dd className="text-right">{g.days_since_meeting === null || g.days_since_meeting === undefined ? (g.last_meeting_on ?? '—') : `${g.days_since_meeting} din pehle`}</dd>
            {board.kind === 'vo' && <><dt>Panchasutra</dt><dd className="text-right tabular-nums">{g.panchasutra_ok}/5</dd></>}
            {g.cif_outstanding > 0 && <><dt>CIF baaki</dt><dd className="text-right tabular-nums">{rupees(g.cif_outstanding)}</dd></>}
          </dl>
        </Card>
      ))}
      {here?.kind === 'vo' && (
        <>
          <h2 className="pt-2 text-xl font-bold">Samudayik nivesh kosh (CIF)</h2>
          {loans.length === 0 && <p className="text-stone-600">Abhi koi maang nahin.</p>}
          {loans.map((l) => <CifRow key={l.cif_id} loan={l} speaker={speaker} listener={listener} onChanged={reload} onSign={onSign} />)}
        </>
      )}
      {inbox && inbox.groups.length > 0 && (
        <>
          <h2 className="pt-2 text-xl font-bold">Muhar (seal)</h2>
          {inbox.groups.map((g) => (
            <button key={g.group_id} type="button" onClick={() => tell(g.line)}
              className="flex min-h-14 items-center gap-3 rounded-2xl bg-white px-4 text-left shadow-sm ring-1 ring-stone-200">
              {g.books_ok ? <BadgeCheck className="size-6 text-emerald-700" aria-hidden /> : <ShieldAlert className="size-6 text-red-700" aria-hidden />}
              <span className="flex-1">{g.name}</span>
              <span className="tabular-nums text-stone-600">{g.seals.length} muhar</span>
            </button>
          ))}
        </>
      )}
      <ErrorNote>{error}</ErrorNote>
    </PhoneFrame>
  )
}
