// Her loans (section 5 & section 11.2): what is left, next instalment, schedule, overdue badge,
// Loan maangiye request flow, and paying an instalment by UPI.
import { CalendarClock, ChevronDown, ChevronUp, HandCoins, IndianRupee, Volume2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { PhoneFrame } from '../../components/PhoneFrame'
import { EmptyState, ErrorState, LoadingState } from '../../components/States'
import { SyncBadge } from '../../components/SyncBadge'
import { Badge, Button, Card, ErrorNote, rupees } from '../../components/ui'
import { joined, loanLines, nextInstalment, openingLoan } from '../../flow/myBooks'
import * as mine from '../../store/me'
import type { Me } from '../../store/types'
import { shown } from '../../store/types'
import { dateLine, say } from '../../voice/readback'
import type { Listener, Speaker } from '../../voice/types'
import { LoanAsk } from './LoanAsk'
import { t as tt } from '../../i18n'

export function Loan({ me, speaker, listener, ask, onBack, onPay }: {
  me: Me
  speaker: Speaker
  listener: Listener | null
  ask: { amount: number | null } | null
  onBack: () => void
  onPay?: () => void
}) {
  const [asking, setAsking] = useState(ask !== null)
  const [loans, setLoans] = useState<mine.MyLoan[] | null>(null)
  const [stale, setStale] = useState(false)
  const [loading, setLoading] = useState(Boolean(me.member_id))
  const [error, setError] = useState<string | null>(null)
  const [open, setOpen] = useState<string | null>(null)
  const [khataLoan, setKhataLoan] = useState<number | null>(null)
  const [reloadKey, setReloadKey] = useState(0)

  useEffect(() => {
    let alive = true
    if (me.member_id) {
      mine.loans(me.member_id).then(
        (k) => { if (alive) { setLoans(k.value); setStale(k.stale); setLoading(false) } },
        (err) => { if (alive) { setError(shown(err)); setLoading(false) } },
      )
      mine.khata(me.member_id).then((k) => { if (alive) setKhataLoan(k.value.loan) }, () => null)
    }
    return () => { alive = false }
  }, [me.member_id, reloadKey])

  const active = (loans ?? []).filter((l) => l.loan.status === 'active')
  const opening = loans && khataLoan !== null ? openingLoan(khataLoan, loans.map((l) => l.loan)) : null

  return (
    <PhoneFrame
      title={tt('Mera loan')}
      who={me.name}
      online={loans ? !stale : null}
      speaker={speaker}
      help={say('me_help_loan')}
      onBack={onBack}
    >
      {stale && (
        <div role="status" className="flex flex-wrap items-center gap-2 rounded-2xl border border-turmeric/50 bg-turmeric-soft px-4 py-3 text-[0.9375rem] text-ink">
          <SyncBadge state="stale" />
          <span>{say('me_offline').show}</span>
        </div>
      )}

      {asking ? (
        <LoanAsk me={me} speaker={speaker} listener={listener} amount={ask?.amount ?? null} onClose={() => setAsking(false)} />
      ) : (
        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
          <Button icon={HandCoins} className="w-full" onClick={() => setAsking(true)}>{tt('Loan maangiye')}</Button>
          {onPay && <Button kind="secondary" icon={IndianRupee} className="w-full" onClick={onPay}>{tt('UPI se bhariye')}</Button>}
        </div>
      )}

      {loading && <LoadingState label={tt('Loan ki jaankaari load ho rahi hai…')} />}
      {!loading && error && !loans && (
        <ErrorState
          message={error}
          onRetry={() => { setError(null); setLoading(true); setReloadKey((k) => k + 1) }}
        />
      )}

      {opening && (
        <button
          type="button"
          aria-label={opening.line.speak}
          onClick={() => { speaker.cancel(); void speaker.speak(opening.line) }}
          className="space-y-1.5 rounded-[1.125rem] border border-line bg-surface p-5 text-left shadow-[var(--shadow-card)] transition hover:border-primary/40"
        >
          <p className="flex items-center justify-between text-[0.9375rem] font-medium text-ink-soft">
            <span>{tt('Purane hisaab ka loan')}</span>
            <Volume2 className="size-5 text-primary" aria-hidden />
          </p>
          <p className="text-[2rem] font-bold tabular-nums text-ink">
            {rupees(opening.amount)} <span className="text-[1rem] font-normal text-ink-soft">{tt('baaki')}</span>
          </p>
          <p className="text-[0.9375rem] text-ink-soft">{tt('Iski kishtein abhi app mein nahi hain.')}</p>
        </button>
      )}

      {!loading && loans && active.length === 0 && !opening && (
        <EmptyState
          icon={HandCoins}
          title={tt('Abhi koi loan nahi chal raha')}
          message={say('sakhi_no_loan').show}
          line={say('sakhi_no_loan')}
          speaker={speaker}
        />
      )}

      {active.map(({ loan }) => {
        const next = nextInstalment(loan)
        const spoken = joined(loanLines(loan))
        const expanded = open === loan.id
        return (
          <Card key={loan.id} className="space-y-4">
            <button
              type="button"
              aria-label={spoken.speak}
              className="w-full space-y-2 text-left"
              onClick={() => { speaker.cancel(); void speaker.speak(spoken) }}
            >
              <div className="flex items-center justify-between gap-2">
                <p className="text-[0.9375rem] text-ink-soft">
                  {tt('Loan')} {rupees(loan.amount)} · {dateLine(loan.disbursed_on).show}
                </p>
                <Volume2 className="size-5 shrink-0 text-primary" aria-hidden />
              </div>
              <p className="text-[2rem] font-bold leading-tight tabular-nums text-ink">
                {rupees(loan.outstanding)}{' '}
                <span className="text-[1rem] font-normal text-ink-soft">{tt('baaki')}</span>
              </p>
              {next && (
                <div className="flex items-center gap-2 rounded-2xl bg-sage/55 px-3.5 py-2.5 text-[1rem] text-ink">
                  <CalendarClock className="size-5 shrink-0 text-primary" aria-hidden />
                  <span>
                    {tt('Agli kisht')} <b>{dateLine(next.dueOn).show}</b> {tt('ko,')}{' '}
                    <b className="tabular-nums">{rupees(next.amount)}</b>
                  </span>
                </div>
              )}
              {loan.overdue.days_late > 0 && (
                <Badge tone="rose">
                  {loan.overdue.days_late} {tt('din der ·')} {rupees(loan.overdue.amount)} {tt('bakaaya')}
                </Badge>
              )}
            </button>

            <button
              type="button"
              onClick={() => setOpen(expanded ? null : loan.id)}
              aria-expanded={expanded}
              className="flex min-h-12 w-full items-center justify-between rounded-xl border border-line bg-ivory px-3.5 text-[0.9375rem] font-semibold text-primary hover:bg-sage/40"
            >
              <span>{expanded ? tt('Kishtein band karein') : tt('Saari kishtein dekhiye')}</span>
              {expanded ? <ChevronUp className="size-5" aria-hidden /> : <ChevronDown className="size-5" aria-hidden />}
            </button>

            {expanded && (
              <div className="overflow-x-auto rounded-2xl border border-line">
                <table className="w-full text-[0.9375rem] tabular-nums">
                  <thead className="bg-ivory text-left text-[0.875rem] text-ink-soft">
                    <tr>
                      <th className="px-3 py-2.5">#</th>
                      <th className="px-3 py-2.5">{tt('Tareekh')}</th>
                      <th className="px-3 py-2.5 text-right">{tt('Kisht')}</th>
                      <th className="px-3 py-2.5 text-right">{tt('Diya')}</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line">
                    {loan.current.map((i) => (
                      <tr key={i.number}>
                        <td className="px-3 py-2.5 text-ink-soft">{i.number}</td>
                        <td className="px-3 py-2.5 text-ink">{dateLine(i.due_on).show}</td>
                        <td className="px-3 py-2.5 text-right font-semibold text-ink">{rupees(i.principal + i.interest)}</td>
                        <td className="px-3 py-2.5 text-right font-semibold text-in">{rupees(i.paid_principal + i.paid_interest)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        )
      })}

      {loans && <ErrorNote>{error}</ErrorNote>}
    </PhoneFrame>
  )
}
