// Loan maangiye: her own loan request from her own phone. She fills (or her voice home fills) the
// amount, the months and what for; the server reads it back to her, and only her "haan" (spoken or
// tapped) sends it to the group, which decides in its next meeting. Nothing moves money here.
import { Check, HandCoins, Mic, Volume2, X } from 'lucide-react'
import { useState } from 'react'
import { Button, ErrorNote } from '../../components/ui'
import * as mine from '../../store/me'
import type { Line, Me } from '../../store/types'
import { shown } from '../../store/types'
import { yesNo } from '../../voice/parse/intents'
import { say } from '../../voice/readback'
import type { Listener, Speaker } from '../../voice/types'

const input = 'w-full min-h-12 rounded-xl border border-stone-300 bg-white px-3 text-xl tabular-nums'

export function LoanAsk({ me, speaker, listener, amount, onClose }: {
  me: Me
  speaker: Speaker
  listener: Listener | null
  amount: number | null          // what she said to the voice home, heard by our own parser
  onClose: () => void
}) {
  const [draft, setDraft] = useState({ amount: amount ? String(amount) : '', months: '12', purpose: '' })
  const [asking, setAsking] = useState<{ id: string; line: Line } | null>(null)
  const [done, setDone] = useState<Line | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const rupees = Number(draft.amount)
  const months = Number(draft.months)
  const ready = Number.isInteger(rupees) && rupees > 0 && Number.isInteger(months) && months > 0 && draft.purpose.trim() !== ''

  async function answer(said: 'haan' | 'nahi') {
    if (!asking) return
    setBusy(true)
    setError(null)
    try {
      const row = await mine.answerLoan(asking.id, said)
      const line = say(row.status === 'requested' ? 'me_loan_ask_sent' : 'me_loan_ask_dropped')
      setAsking(null)
      setDone(line)
      speaker.cancel()
      void speaker.speak(line)
    } catch (err) {
      setError(shown(err))
    } finally {
      setBusy(false)
    }
  }

  /** Her "haan" or "nahi" by voice, after the read-back. Taps work too. */
  async function hear() {
    if (!listener) return
    const heard = await listener.listen({ timeoutMs: 7000 })
    if (heard.kind !== 'heard') return
    const said = heard.alternatives.map((a) => yesNo(a.text)).find(Boolean)
    if (said) await answer(said === 'yes' ? 'haan' : 'nahi')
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
    setAsking(null)        // a changed amount is read back again before her "haan"
  }

  return (
    <section className="space-y-4 rounded-2xl bg-white p-4 shadow-sm ring-1 ring-emerald-300">
      <h2 className="flex items-center gap-2 text-xl font-bold"><HandCoins className="size-5 text-emerald-700" aria-hidden /> Loan maangiye</h2>
      <label className="block space-y-1">
        <span className="text-stone-600">Kitne rupaye</span>
        <input inputMode="numeric" value={draft.amount} onChange={(e) => edit({ amount: e.target.value.replace(/\D/g, '') })}
          className={input} placeholder="0" />
      </label>
      <label className="block space-y-1">
        <span className="text-stone-600">Kitne mahine mein lautayengi</span>
        <input inputMode="numeric" value={draft.months} onChange={(e) => edit({ months: e.target.value.replace(/\D/g, '') })} className={input} />
      </label>
      <label className="block space-y-1">
        <span className="text-stone-600">Kis kaam ke liye</span>
        <input value={draft.purpose} onChange={(e) => edit({ purpose: e.target.value })} className={input} placeholder="Jaise: bakri khareedna" />
      </label>
      {asking ? (
        <div className="space-y-3 rounded-2xl bg-amber-50 p-4">
          <p lang="hi" className="text-xl">{asking.line.show}</p>
          <div className="flex flex-wrap gap-3">
            <Button icon={Check} disabled={busy} onClick={() => void answer('haan')}>Haan</Button>
            <Button kind="secondary" icon={X} disabled={busy} onClick={() => void answer('nahi')}>Nahi</Button>
            {listener && <Button kind="ghost" icon={Mic} disabled={busy} onClick={() => void hear()}>Bolkar</Button>}
          </div>
        </div>
      ) : (
        <div className="flex flex-wrap gap-3">
          <Button icon={Volume2} disabled={!ready || busy} onClick={() => void readBack()}>Padh kar sunaiye</Button>
          <Button kind="ghost" onClick={() => { speaker.cancel(); onClose() }}>Band karein</Button>
        </div>
      )}
      {done && <p className="rounded-2xl bg-emerald-50 p-3 text-lg text-emerald-900">{done.show}</p>}
      <ErrorNote>{error}</ErrorNote>
    </section>
  )
}
