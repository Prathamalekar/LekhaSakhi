// "UPI se bhariye" (bank.upi): she pays the group by UPI, straight into the SHG's bank account. The
// phone opens her UPI app with the link (or shows it as a QR for another phone). When the bank's credit
// is matched (the treasurer imports the statement or passbook), it is read back here, and it counts
// only after her "haan".
import { ExternalLink, IndianRupee, QrCode } from 'lucide-react'
import { useEffect, useState } from 'react'
import { PhoneFrame } from '../../components/PhoneFrame'
import { EmptyState } from '../../components/States'
import { Badge, Button, Card, ErrorNote, Field, inputClass, rupees } from '../../components/ui'
import * as mine from '../../store/me'
import type { Line, Me, UpiLink, UpiRequest } from '../../store/types'
import { shown } from '../../store/types'
import { say } from '../../voice/readback'
import type { Listener, Speaker } from '../../voice/types'
import { HaanCard } from './HaanCard'
import { t as tt } from '../../i18n'

const STATUS: Record<string, [string, 'amber' | 'sky' | 'green' | 'stone']> = {
  open: ['Bank mein aane ka intezaar', 'amber'],
  heard: ['Bank mein aa gaya: haan kahiye', 'sky'],
  paid: ['Jama ho gaya', 'green'],
}

function Qr({ link }: { link: string }) {
  const m = mine.upiQr(link)
  const n = m.length
  return (
    <svg viewBox={`-2 -2 ${n + 4} ${n + 4}`} className="mx-auto size-56 rounded-xl bg-white" role="img" aria-label={tt('UPI QR code')}>
      {m.flatMap((row, r) => row.map((dark, c) => (dark ? <rect key={`${r}-${c}`} x={c} y={r} width={1} height={1} fill="#000" /> : null)))}
    </svg>
  )
}

export function PayUpi({ me, speaker, listener, onBack }: {
  me: Me
  speaker: Speaker
  listener: Listener | null
  onBack: () => void
}) {
  const [purpose, setPurpose] = useState<'savings' | 'repayment'>('savings')
  const [amount, setAmount] = useState('')
  const [made, setMade] = useState<UpiLink | null>(null)
  const [showQr, setShowQr] = useState(false)
  const [payments, setPayments] = useState<UpiRequest[]>([])
  const [asking, setAsking] = useState<{ id: string; line: Line } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [version, setVersion] = useState(0)

  useEffect(() => {
    let alive = true
    if (me.member_id) mine.myUpiPayments(me.member_id).then((p) => { if (alive) setPayments(p) }, () => undefined)
    return () => { alive = false }
  }, [me.member_id, version])

  async function make() {
    if (!me.member_id) return
    setError(null)
    try {
      setMade(await mine.payByUpi(me.member_id, Number(amount), purpose))
    } catch (err) {
      setError(shown(err))
    }
  }

  async function answer(said: { text?: string; decision?: 'yes' | 'no' }) {
    if (!asking) return
    const words = said.decision === 'yes' ? 'haan' : said.decision === 'no' ? 'nahi' : said.text ?? ''
    await mine.answerUpi(asking.id, words)
    setAsking(null)
    setVersion((v) => v + 1)
  }

  if (!me.member_id) {
    return (
      <PhoneFrame title={tt('UPI se bhariye')} who={me.name} online={null} speaker={speaker} help={say('me_help_loan')} sayOnOpen={false} onBack={onBack}>
        <EmptyState icon={IndianRupee} title={tt('Aap samooh ki sadasya nahi hain')} message="UPI se sadasya apni bachat ya kisht bharti hai." />
      </PhoneFrame>
    )
  }

  return (
    <PhoneFrame title={tt('UPI se bhariye')} who={me.name} online={null} speaker={speaker} help={say('me_help_loan')} sayOnOpen={false} onBack={onBack}>
      {asking && <HaanCard line={asking.line} speaker={speaker} listener={listener} onAnswer={answer} onEdit={() => setAsking(null)} />}

      {!made ? (
        <Card className="space-y-3.5">
          <div className="grid grid-cols-2 gap-2.5">
            {(['savings', 'repayment'] as const).map((p) => (
              <button key={p} type="button" aria-pressed={purpose === p} onClick={() => setPurpose(p)}
                className={`min-h-12 rounded-2xl border font-semibold transition ${purpose === p ? 'border-primary bg-primary text-surface' : 'border-line bg-ivory text-ink hover:bg-sage/40'}`}>
                {p === 'savings' ? tt('Bachat') : tt('Loan ki kisht')}
              </button>
            ))}
          </div>
          <Field label={tt('Kitne rupaye (₹)')}>
            <input inputMode="numeric" value={amount} placeholder="0" onChange={(e) => setAmount(e.target.value.replace(/\D/g, ''))}
              className={`${inputClass} text-[1.375rem] font-bold tabular-nums`} />
          </Field>
          <Button icon={IndianRupee} className="w-full" disabled={!Number(amount)} onClick={() => void make()}>{tt('UPI link banaiye')}</Button>
          <p className="text-[0.875rem] text-ink-soft">{tt('Paisa seedha samooh ke bank khaate mein jaata hai. Bank mein aane ke baad aapko sunaya jaayega; aapki “haan” ke baad hi jama hoga.')}</p>
        </Card>
      ) : (
        <Card className="space-y-3">
          <p className="text-[1.125rem] font-semibold text-ink">{rupees(made.request.amount)} · {purpose === 'savings' ? tt('Bachat') : tt('Kisht')}</p>
          <a href={made.link} className="flex min-h-[3.25rem] items-center justify-center gap-2 rounded-2xl bg-primary px-5 font-semibold text-surface">
            <ExternalLink className="size-5" aria-hidden /> {tt('UPI app kholiye')}
          </a>
          <Button kind="secondary" icon={QrCode} className="w-full" onClick={() => setShowQr(!showQr)}>{showQr ? tt('QR band') : tt('QR dikhaiye (doosre phone se)')}</Button>
          {showQr && <Qr link={made.link} />}
          <Button kind="ghost" className="w-full" onClick={() => { setMade(null); setAmount(''); setVersion((v) => v + 1) }}>{tt('Ho gaya')}</Button>
        </Card>
      )}

      {payments.length > 0 && (
        <section className="space-y-2">
          <h3 className="text-[1.0625rem] font-semibold text-ink">{tt('Mere UPI bhugtaan')}</h3>
          {payments.map((p) => {
            const [label, tone] = STATUS[p.status] ?? [p.status, 'stone']
            return (
              <Card key={p.id} className="flex items-center gap-3 py-3">
                <div className="min-w-0 flex-1">
                  <p className="font-semibold tabular-nums text-ink">{rupees(p.amount)} · {p.purpose === 'savings' ? tt('Bachat') : tt('Kisht')}</p>
                  <p className="text-[0.875rem] text-ink-soft">{new Date(p.created_at).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })}</p>
                </div>
                {p.status === 'heard' && p.line
                  ? <Button className="min-h-10 px-3" onClick={() => setAsking({ id: p.id, line: p.line! })}>{tt('Suniye, haan kahiye')}</Button>
                  : <Badge tone={tone}>{tt(label)}</Badge>}
              </Card>
            )
          })}
        </section>
      )}
      <ErrorNote>{error}</ErrorNote>
    </PhoneFrame>
  )
}
