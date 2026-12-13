// Loan maangiye: her own loan request from her own phone. Read back before her "haan" (voice or tap);
// claims local mic while listening so two mics never listen simultaneously.
import { Check, CircleCheck, HandCoins, Hourglass, Mic, Pencil, Volume2, X } from 'lucide-react'
import { useState } from 'react'
import { Button, Card, ErrorNote, Field, inputClass, rupees as formatMoney } from '../../components/ui'
import { Waveform } from '../../components/Waveform'
import { claimLocalMic } from '../../design/sakhiUi'
import * as mine from '../../store/me'
import type { Line, Me } from '../../store/types'
import { shown } from '../../store/types'
import { yesNo } from '../../voice/parse/intents'
import { say } from '../../voice/readback'
import type { Listener, Speaker } from '../../voice/types'
import { t as tt } from '../../i18n'

export function LoanAsk({ me, speaker, listener, amount, onClose }: {
  me: Me
  speaker: Speaker
  listener: Listener | null
  amount: number | null
  onClose: () => void
}) {
  const [draft, setDraft] = useState({ amount: amount ? String(amount) : '', months: '12', purpose: '' })
  const [asking, setAsking] = useState<{ id: string; line: Line } | null>(null)
  const [listening, setListening] = useState(false)
  const [done, setDone] = useState<Line | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const rupees = Number(draft.amount)
  const months = Number(draft.months)
  const ready = Number.isInteger(rupees) && rupees > 0 && Number.isInteger(months) && months > 0 && draft.purpose.trim() !== ''

  async function answer(said: 'haan' | 'nahi', keepEditing = false) {
    if (!asking) return
    listener?.abort()
    setListening(false)
    setBusy(true)
    setError(null)
    try {
      const row = await mine.answerLoan(asking.id, said)
      setAsking(null)
      if (!keepEditing) {
        const line = say(row.status === 'requested' ? 'me_loan_ask_sent' : 'me_loan_ask_dropped')
        setDone(line)
        speaker.cancel()
        void speaker.speak(line)
      }
    } catch (err) {
      setError(shown(err))
    } finally {
      setBusy(false)
    }
  }

  /** Her "haan" or "nahi" by voice, after the read-back. Taps work too. */
  async function hear() {
    if (!listener) return
    const release = claimLocalMic()
    setListening(true)
    try {
      const heard = await listener.listen({ timeoutMs: 7000 })
      setListening(false)
      release()
      if (heard.kind !== 'heard') return
      const said = heard.alternatives.map((a) => yesNo(a.text)).find(Boolean)
      if (said) await answer(said === 'yes' ? 'haan' : 'nahi')
    } finally {
      setListening(false)
      release()
    }
  }

  async function readBack() {
    if (!me.member_id || !ready) return
    setBusy(true)
    setError(null)
    setDone(null)
    try {
      const r = await mine.askForLoan(me.member_id, { amount: rupees, period_months: months, purpose: draft.purpose.trim() })
      setAsking({ id: r.request.id, line: r.line })
      speaker.cancel()
      await speaker.speak(r.line)
      await speaker.speak(say('me_loan_ask_haan'))
      setBusy(false)
      await hear()
    } catch (err) {
      setError(shown(err))
      setBusy(false)
    }
  }

  const edit = (change: Partial<typeof draft>) => {
    setDraft({ ...draft, ...change })
    setAsking(null) // a changed amount is read back again before her "haan"
  }

  return (
    <Card className="space-y-4 border-primary/35 animate-fade-up">
      <div className="flex items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 text-[1.25rem] font-semibold text-ink">
          <HandCoins className="size-5 text-primary" aria-hidden />
          {tt('Loan maangiye')}
        </h2>
        <button
          type="button"
          onClick={() => { speaker.cancel(); listener?.abort(); onClose() }}
          className="inline-flex min-h-11 items-center gap-1 rounded-xl px-2.5 text-[0.9375rem] font-semibold text-ink-soft hover:bg-sage/40"
        >
          <X className="size-4" aria-hidden />
          <span>{tt('Band')}</span>
        </button>
      </div>

      <Field label={tt('Kitne rupaye (₹)')}>
        <input
          inputMode="numeric"
          value={draft.amount}
          onChange={(e) => edit({ amount: e.target.value.replace(/\D/g, '') })}
          className={`${inputClass} text-[1.375rem] font-bold tabular-nums`}
          placeholder="0"
        />
      </Field>

      <Field label={tt('Kitne mahine mein lautayengi')}>
        <input
          inputMode="numeric"
          value={draft.months}
          onChange={(e) => edit({ months: e.target.value.replace(/\D/g, '') })}
          className={`${inputClass} tabular-nums`}
        />
      </Field>

      <Field label={tt('Kis kaam ke liye')}>
        <input
          value={draft.purpose}
          onChange={(e) => edit({ purpose: e.target.value })}
          className={inputClass}
          placeholder={tt('Jaise: bakri khareedna')}
        />
      </Field>

      {asking ? (
        <div className="animate-pop space-y-4 rounded-2xl border-2 border-turmeric bg-turmeric-soft/50 p-4">
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-turmeric px-3 py-0.5 text-[0.875rem] font-semibold text-ink">
              <Hourglass className="size-4" aria-hidden />
              {busy ? tt('Padh kar suna rahe hain…') : tt('Haan ka intezaar')}
            </span>
            <span className="text-[1.125rem] font-bold tabular-nums text-ink">{formatMoney(rupees)}</span>
          </div>

          <div className="rounded-xl border border-line bg-surface p-3.5">
            <p className="text-[0.8125rem] font-semibold uppercase tracking-wide text-ink-soft">{tt('Maine suna')}</p>
            <p lang="hi" className="mt-1 text-[1.125rem] font-semibold text-ink">{asking.line.show}</p>
          </div>

          {listening && (
            <div className="flex items-center justify-center gap-3 rounded-xl bg-surface px-3 py-2 text-[0.9375rem] font-semibold text-ink">
              <Waveform active size="sm" tone="primary" />
              <span>{tt('Sun rahi hoon… “Haan” ya “Nahi” boliye')}</span>
            </div>
          )}

          <div className="space-y-2.5">
            <Button icon={Check} className="w-full" disabled={busy} onClick={() => void answer('haan')}>
              {tt('Haan, arzi bhejiye')}
            </Button>
            <div className="grid grid-cols-2 gap-2.5">
              <Button kind="secondary" icon={Pencil} disabled={busy} onClick={() => void answer('nahi', true)}>
                {tt('Badliye')}
              </Button>
              <Button kind="danger" icon={X} disabled={busy} onClick={() => void answer('nahi')}>
                {tt('Radd')}
              </Button>
            </div>
            {listener && (
              <Button kind="ghost" icon={Mic} className="w-full" disabled={busy || listening} onClick={() => void hear()}>
                {tt('Bolkar “Haan” kahiye')}
              </Button>
            )}
          </div>
          <p className="text-center text-[0.875rem] text-ink-soft">{tt('Aapke “haan” ke bina arzi nahi bheji jaati.')}</p>
        </div>
      ) : (
        <div className="flex flex-wrap gap-2.5">
          <Button icon={Volume2} className="flex-1" disabled={!ready || busy} onClick={() => void readBack()}>
            {tt('Padh kar sunaiye')}
          </Button>
          <Button kind="ghost" onClick={() => { speaker.cancel(); onClose() }}>{tt('Band karein')}</Button>
        </div>
      )}

      {done && (
        <div className="animate-pop flex items-center gap-3 rounded-2xl border border-in/30 bg-in-soft p-4 text-[1rem] font-medium text-in">
          <CircleCheck className="size-6 shrink-0" aria-hidden />
          <span>{done.show}</span>
        </div>
      )}
      <ErrorNote>{error}</ErrorNote>
    </Card>
  )
}
