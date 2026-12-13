// Gram sangathan (VO / CLF) view on an office bearer's phone: each group under it in totals
// (never a member's name or balance), alerts, seal inbox, CIF loans, and disputes members sent the VO.
import { AlertTriangle, BadgeCheck, HandCoins, Network, ShieldAlert, Volume2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { VoDisputes } from './VoDisputes'
import { VoLinkCode } from './VoLinkCode'
import { PhoneFrame } from '../../components/PhoneFrame'
import { EmptyState, ErrorState, LoadingState } from '../../components/States'
import { Badge, Button, Card, ErrorNote, Field, inputClass, rupees } from '../../components/ui'
import * as fed from '../../store/federation'
import type { CifLoan, FederationDashboard, Line, Me, SealInbox } from '../../store/types'
import { shown } from '../../store/types'
import { say } from '../../voice/readback'
import { askSakhi } from '../../voice/sakhiBus'
import type { Listener, Speaker } from '../../voice/types'
import { HaanCard } from './HaanCard'
import { t as tt } from '../../i18n'

const CIF_STATUS: Record<string, [string, 'stone' | 'green' | 'amber' | 'primary' | 'rose']> = {
  requested: ['Maang aayi hai', 'amber'],
  proposed: ['Hastakshar baaki', 'amber'],
  active: ['Chalu', 'primary'],
  declined: ['Mana kiya', 'rose'],
  closed: ['Poora lauta', 'green'],
}

/** One CIF loan or request, and what the VO can do with it now. */
function CifRow({ loan, speaker, listener, onChanged, onSign }: {
  loan: CifLoan
  speaker: Speaker
  listener: Listener | null
  onChanged: () => void
  onSign: () => void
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

  const [statusLabel, statusTone] = CIF_STATUS[loan.status] ?? [loan.status, 'stone' as const]

  return (
    <Card className="space-y-3">
      <button type="button" aria-label={loan.line.speak} onClick={() => tell(loan.line)} className="w-full space-y-1.5 text-left">
        <div className="flex items-center justify-between gap-2">
          <span className="text-[1.125rem] font-semibold text-ink">{loan.shg_name}</span>
          <Badge tone={statusTone}>{tt(statusLabel)}</Badge>
        </div>
        <p className="text-[1.5rem] font-bold tabular-nums text-ink">
          {rupees(loan.amount)}{' '}
          <span className="text-[0.9375rem] font-normal text-ink-soft">{loan.period_months} {tt('mahine')}</span>
        </p>
        {loan.purpose && <p className="text-[0.9375rem] text-ink-soft">{loan.purpose}</p>}
        {loan.status === 'active' && (
          <p className="text-[0.9375rem] text-ink-soft">
            {tt('Baaki:')} <b className="tabular-nums text-ink">{rupees(loan.outstanding)}</b>
          </p>
        )}
      </button>

      {loan.status === 'requested' && (
        <div className="space-y-3 border-t border-line pt-3">
          <Field label={tt('Saalana byaaj (%)')}>
            <input className={inputClass} inputMode="decimal" value={rate} onChange={(e) => setRate(e.target.value)} />
          </Field>
          <Button className="w-full" onClick={() => void run(() => fed.approveCif(loan.cif_id, Number(rate)))}>
            {tt('Padadhikariyon ko bhejiye')}
          </Button>
          <Field label={tt('Mana karne ka kaaran')}>
            <input className={inputClass} value={reason} onChange={(e) => setReason(e.target.value)} />
          </Field>
          <Button kind="danger" className="w-full" disabled={!reason.trim()} onClick={() => void run(() => fed.declineCif(loan.cif_id, reason))}>
            {tt('Mana kijiye')}
          </Button>
        </div>
      )}

      {loan.status === 'proposed' && (
        <Button className="w-full" onClick={onSign}>{tt('Manzoori: hastakshar kijiye')}</Button>
      )}

      {loan.status === 'active' && !asking && (
        <div className="grid grid-cols-2 gap-2.5 border-t border-line pt-3">
          <Field label={tt('Moondhan (₹)')}>
            <input
              className={`${inputClass} tabular-nums`}
              inputMode="numeric"
              value={paid.principal}
              onChange={(e) => setPaid({ ...paid, principal: e.target.value.replace(/\D/g, '') })}
            />
          </Field>
          <Field label={tt('Byaaj (₹)')}>
            <input
              className={`${inputClass} tabular-nums`}
              inputMode="numeric"
              value={paid.interest}
              onChange={(e) => setPaid({ ...paid, interest: e.target.value.replace(/\D/g, '') })}
            />
          </Field>
          <Button className="col-span-2" icon={HandCoins} onClick={() => void readBack()}>
            {tt('Vaapsi likhiye')}
          </Button>
        </div>
      )}

      {asking && <HaanCard line={asking.line} speaker={speaker} listener={listener} onAnswer={answer} />}
      <ErrorNote>{error}</ErrorNote>
    </Card>
  )
}

export function Federation({ me, speaker, listener, onBack, onSign }: {
  me: Me
  speaker: Speaker
  listener: Listener | null
  onBack?: () => void
  onSign: () => void
}) {
  const places = me.federations ?? []
  const [chosen, setChosen] = useState(places[0]?.group_id ?? null)
  const [board, setBoard] = useState<FederationDashboard | null>(null)
  const [loading, setLoading] = useState(Boolean(places[0]))
  const [loans, setLoans] = useState<CifLoan[]>([])
  const [inbox, setInbox] = useState<SealInbox | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [version, setVersion] = useState(0)
  const reload = () => setVersion((v) => v + 1)
  const here = places.find((f) => f.group_id === chosen)

  useEffect(() => {
    if (!chosen) return
    let alive = true
    Promise.all([
      fed.dashboard(chosen),
      here?.kind === 'vo' ? fed.cifLoans(chosen) : Promise.resolve({ loans: [] }),
      here?.kind === 'vo' ? fed.seals(chosen) : Promise.resolve(null),
    ]).then(
      ([b, c, s]) => { if (alive) { setBoard(b); setLoans(c.loans); setInbox(s); setError(null); setLoading(false) } },
      (e) => { if (alive) { setError(shown(e)); setLoading(false) } },
    )
    return () => { alive = false }
  }, [chosen, here?.kind, version])

  const tell = (line: Line) => { speaker.cancel(); void speaker.speak(line) }

  return (
    <PhoneFrame
      title={here?.name ?? tt('Gram sangathan')}
      who={me.name}
      online={board ? true : null}
      speaker={speaker}
      help={say('me_help_federation')}
      onBack={onBack}
      onMic={() => askSakhi(true)}
    >
      {places.length > 1 && (
        <div className="flex flex-wrap gap-2">
          {places.map((f) => (
            <button
              key={f.group_id}
              type="button"
              aria-pressed={f.group_id === chosen}
              onClick={() => { setChosen(f.group_id); setLoading(true) }}
              className={`min-h-12 rounded-full border px-4 text-[0.9375rem] font-semibold transition ${
                f.group_id === chosen
                  ? 'border-primary bg-primary text-surface'
                  : 'border-line bg-surface text-ink hover:bg-sage/40'
              }`}
            >
              {f.name}
            </button>
          ))}
        </div>
      )}

      {loading && <LoadingState label={tt('Gram sangathan ka haal load ho raha hai…')} />}
      {!loading && error && !board && (
        <ErrorState message={error} onRetry={() => { setError(null); setLoading(true); reload() }} />
      )}

      {!loading && places.length === 0 && (
        <EmptyState icon={Network} title={tt('Koi sangathan juda nahi')} message="Aap abhi kisi VO ya CLF se judi nahi hain." />
      )}

      {board && (
        <button
          type="button"
          aria-label={board.line.speak}
          onClick={() => tell(board.line)}
          className="grid grid-cols-2 gap-3 text-left"
        >
          <span className="rounded-[1.125rem] bg-primary p-4 text-surface shadow-[var(--shadow-card)]">
            <span className="flex items-center justify-between text-[0.875rem] text-sage">
              <span>{board.kind === 'clf' ? tt('Gram sangathan') : tt('Samooh')}</span>
              <Volume2 className="size-4" aria-hidden />
            </span>
            <span className="mt-1 block text-[2rem] font-bold tabular-nums">{board.totals.groups}</span>
          </span>
          <span className="rounded-[1.125rem] border border-line bg-surface p-4 shadow-[var(--shadow-card)]">
            <span className="block text-[0.875rem] text-ink-soft">{tt('Kul bachat')}</span>
            <span className="mt-1 block text-[1.5rem] font-bold tabular-nums text-in">{rupees(board.totals.savings)}</span>
          </span>
          <span className="rounded-[1.125rem] border border-line bg-surface p-4 shadow-[var(--shadow-card)]">
            <span className="block text-[0.875rem] text-ink-soft">{tt('Sadasyon par karz')}</span>
            <span className="mt-1 block text-[1.5rem] font-bold tabular-nums text-ink">{rupees(board.totals.loans_out)}</span>
          </span>
          <span className="rounded-[1.125rem] border border-line bg-surface p-4 shadow-[var(--shadow-card)]">
            <span className="block text-[0.875rem] text-ink-soft">{tt('Bakaaya')}</span>
            <span className="mt-1 block text-[1.5rem] font-bold tabular-nums text-out">{rupees(board.totals.overdue)}</span>
          </span>
        </button>
      )}

      {board && board.alerts.length > 0 && (
        <Card className="space-y-2 border-turmeric/60 bg-turmeric-soft/50">
          <p className="flex items-center gap-2 text-[1.0625rem] font-semibold text-ink">
            <AlertTriangle className="size-5 shrink-0" aria-hidden />
            {tt('Chetaavniyaan')}
          </p>
          <ul className="divide-y divide-line">
            {board.alerts.map((a) => (
              <li key={`${a.group_id}-${a.rule}`}>
                <button
                  type="button"
                  aria-label={a.line.speak}
                  onClick={() => tell(a.line)}
                  className="flex min-h-12 w-full items-center justify-between gap-2 py-2.5 text-left text-[1rem] text-ink"
                >
                  <span>{a.line.show}</span>
                  <Volume2 className="size-4 shrink-0 text-primary" aria-hidden />
                </button>
              </li>
            ))}
          </ul>
        </Card>
      )}

      {board?.groups.map((g) => (
        <Card key={g.group_id} className="space-y-3">
          <p className="flex items-center gap-2 text-[1.125rem] font-semibold text-ink">
            <Network className="size-5 text-primary" aria-hidden />
            {g.name}
          </p>
          <dl className="grid grid-cols-2 gap-x-3 gap-y-1.5 text-[0.9375rem]">
            <dt className="text-ink-soft">{tt('Sadasya')}</dt><dd className="text-right font-semibold tabular-nums text-ink">{g.members}</dd>
            <dt className="text-ink-soft">{tt('Bachat')}</dt><dd className="text-right font-semibold tabular-nums text-in">{rupees(g.savings)}</dd>
            <dt className="text-ink-soft">{tt('Karz baaki')}</dt><dd className="text-right font-semibold tabular-nums text-ink">{rupees(g.loans_out)}</dd>
            <dt className="text-ink-soft">{tt('Der se chukaane wale')}</dt><dd className="text-right font-semibold tabular-nums text-out">{g.late_borrowers}</dd>
            <dt className="text-ink-soft">{tt('Pichhli baithak')}</dt>
            <dd className="text-right font-semibold text-ink">
              {g.days_since_meeting === null || g.days_since_meeting === undefined ? (g.last_meeting_on ?? '—') : tt('{0} din pehle', g.days_since_meeting)}
            </dd>
            {board.kind === 'vo' && (
              <>
                <dt className="text-ink-soft">{tt('Panchasutra')}</dt>
                <dd className="text-right font-semibold tabular-nums text-ink">{g.panchasutra_ok}/5</dd>
              </>
            )}
            {g.cif_outstanding > 0 && (
              <>
                <dt className="text-ink-soft">{tt('CIF baaki')}</dt>
                <dd className="text-right font-semibold tabular-nums text-ink">{rupees(g.cif_outstanding)}</dd>
              </>
            )}
          </dl>
        </Card>
      ))}

      {here?.kind === 'vo' && (
        <section className="space-y-3">
          <h2 className="pt-1 text-[1.25rem] font-semibold text-ink">{tt('Samudayik nivesh kosh (CIF)')}</h2>
          {loans.length === 0 && (
            <Card className="text-[0.9375rem] text-ink-soft">{tt('Abhi koi maang nahin.')}</Card>
          )}
          {loans.map((l) => (
            <CifRow key={l.cif_id} loan={l} speaker={speaker} listener={listener} onChanged={reload} onSign={onSign} />
          ))}
        </section>
      )}

      {inbox && inbox.groups.length > 0 && (
        <section className="space-y-2.5">
          <h2 className="pt-1 text-[1.25rem] font-semibold text-ink">{tt('Muhar (seal)')}</h2>
          {inbox.groups.map((g) => (
            <button
              key={g.group_id}
              type="button"
              aria-label={g.line.speak}
              onClick={() => tell(g.line)}
              className="flex min-h-14 w-full items-center gap-3 rounded-2xl border border-line bg-surface px-4 py-3 text-left shadow-[var(--shadow-card)] transition hover:border-primary/40"
            >
              {g.books_ok ? (
                <BadgeCheck className="size-6 shrink-0 text-in" aria-hidden />
              ) : (
                <ShieldAlert className="size-6 shrink-0 text-out" aria-hidden />
              )}
              <span className="min-w-0 flex-1 font-semibold text-ink">{g.name}</span>
              <Badge tone={g.books_ok ? 'green' : 'rose'}>
                {g.books_ok ? tt('{0} muhar · theek', g.seals.length) : tt('Jaanch karein')}
              </Badge>
            </button>
          ))}
        </section>
      )}

      {here?.kind === 'vo' && chosen && <VoDisputes voId={chosen} speaker={speaker} />}
      {chosen && <VoLinkCode voId={chosen} speaker={speaker} />}
      {board && <ErrorNote>{error}</ErrorNote>}
    </PhoneFrame>
  )
}
