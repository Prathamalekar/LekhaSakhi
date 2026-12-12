// Her loans (section 11.2): what is left, the next instalment, and how late if late; the whole
// card is spoken when she taps it, only to her. "Loan maangiye" asks the group for a new one.
import { HandCoins } from 'lucide-react'
import { useEffect, useState } from 'react'
import { PhoneFrame } from '../../components/PhoneFrame'
import { Badge, Button, ErrorNote, rupees } from '../../components/ui'
import { joined, loanLines, nextInstalment, openingLoan } from '../../flow/myBooks'
import * as mine from '../../store/me'
import type { Me } from '../../store/types'
import { shown } from '../../store/types'
import { dateLine, say } from '../../voice/readback'
import type { Listener, Speaker } from '../../voice/types'
import { LoanAsk } from './LoanAsk'

export function Loan({ me, speaker, listener, ask, onBack }: {
  me: Me
  speaker: Speaker
  listener: Listener | null
  ask: { amount: number | null } | null     // from her voice home: open the request, amount filled
  onBack: () => void
}) {
  const [asking, setAsking] = useState(ask !== null)
  const [loans, setLoans] = useState<mine.MyLoan[] | null>(null)
  const [stale, setStale] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [open, setOpen] = useState<string | null>(null)
  const [khataLoan, setKhataLoan] = useState<number | null>(null)

  useEffect(() => {
    let alive = true
    if (me.member_id) {
      mine.loans(me.member_id).then((k) => { if (alive) { setLoans(k.value); setStale(k.stale) } },
        (err) => { if (alive) setError(shown(err)) })
      mine.khata(me.member_id).then((k) => { if (alive) setKhataLoan(k.value.loan) }, () => null)
    }
    return () => { alive = false }
  }, [me.member_id])

  const active = (loans ?? []).filter((l) => l.loan.status === 'active')
  const opening = loans && khataLoan !== null ? openingLoan(khataLoan, loans.map((l) => l.loan)) : null

  return (
    <PhoneFrame title="Mera loan" who={me.name} online={loans ? !stale : null} speaker={speaker} help={say('me_help_loan')} onBack={onBack}>
      {stale && <p className="rounded-2xl bg-amber-50 p-3 text-amber-900">{say('me_offline').show}</p>}
      {asking
        ? <LoanAsk me={me} speaker={speaker} listener={listener} amount={ask?.amount ?? null} onClose={() => setAsking(false)} />
        : <Button icon={HandCoins} onClick={() => setAsking(true)}>Loan maangiye</Button>}
      {opening && (
        <button type="button" onClick={() => { speaker.cancel(); void speaker.speak(opening.line) }}
          className="space-y-1 rounded-2xl bg-white p-4 text-left shadow-sm ring-1 ring-stone-200">
          <p className="text-stone-500">Purane hisaab ka loan</p>
          <p className="text-4xl font-bold tabular-nums text-stone-900">{rupees(opening.amount)} <span className="text-lg font-normal text-stone-500">baaki</span></p>
          <p className="text-base text-stone-600">Iski kishtein abhi app mein nahi hain.</p>
        </button>
      )}
      {loans && active.length === 0 && !opening && <p className="rounded-2xl bg-white p-4 ring-1 ring-stone-200">Abhi koi loan nahi chal raha.</p>}
      {active.map(({ loan }) => {
        const next = nextInstalment(loan)
        return (
          <section key={loan.id} className="space-y-3 rounded-2xl bg-white p-4 shadow-sm ring-1 ring-stone-200">
            <button type="button" className="w-full space-y-1 text-left" onClick={() => { speaker.cancel(); void speaker.speak(joined(loanLines(loan))) }}>
              <p className="text-stone-500">Loan {rupees(loan.amount)} · {dateLine(loan.disbursed_on).show}</p>
              <p className="text-4xl font-bold tabular-nums text-stone-900">{rupees(loan.outstanding)} <span className="text-lg font-normal text-stone-500">baaki</span></p>
              {next && <p className="text-xl">Agli kisht <b>{dateLine(next.dueOn).show}</b> ko, <b className="tabular-nums">{rupees(next.amount)}</b></p>}
              {loan.overdue.days_late > 0 && <Badge tone="rose">{loan.overdue.days_late} din der · {rupees(loan.overdue.amount)} bakaaya</Badge>}
            </button>
            <button type="button" className="min-h-12 text-base font-medium text-emerald-800 underline-offset-2 hover:underline"
              onClick={() => setOpen(open === loan.id ? null : loan.id)}>{open === loan.id ? 'Kishtein band karein' : 'Saari kishtein dekhiye'}</button>
            {open === loan.id && (
              <table className="w-full text-base tabular-nums">
                <thead><tr className="text-left text-stone-500"><th>#</th><th>Tareekh</th><th className="text-right">Kisht</th><th className="text-right">Diya</th></tr></thead>
                <tbody>
                  {loan.current.map((i) => (
                    <tr key={i.number} className="border-t border-stone-100">
                      <td className="py-1.5">{i.number}</td>
                      <td>{dateLine(i.due_on).show}</td>
                      <td className="text-right">{rupees(i.principal + i.interest)}</td>
                      <td className="text-right">{rupees(i.paid_principal + i.paid_interest)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>
        )
      })}
      <ErrorNote>{error}</ErrorNote>
    </PhoneFrame>
  )
}
