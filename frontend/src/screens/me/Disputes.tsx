// Her disputes (trust): "Galat hai? Sudhaar maangiye" from an entry, and "Meri shikayatein" with what
// the group decided. Her words are kept as she said them; the group settles each one in an open
// meeting. An open or explained one she may send to her VO ("VO ko bhejiye") with why; the VO's
// advice comes back here, and the group still decides in its meeting.
import { Flag, Forward, Mic, Send, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { PhoneFrame } from '../../components/PhoneFrame'
import { EmptyState, ErrorState, LoadingState } from '../../components/States'
import { Badge, Button, Card, ErrorNote, inputClass } from '../../components/ui'
import { claimLocalMic } from '../../design/sakhiUi'
import { wordsOf } from '../../flow/messages'
import * as disputes from '../../store/disputes'
import type { Dispute, Id, Me } from '../../store/types'
import { shown } from '../../store/types'
import { say } from '../../voice/readback'
import type { Listener, Speaker } from '../../voice/types'
import { t as tt } from '../../i18n'

const STATUS: Record<string, [string, 'amber' | 'sky' | 'green' | 'stone']> = {
  open: ['Baithak mein baat hogi', 'amber'],
  correcting: ['Sudhaar ki manzoori baaki', 'sky'],
  corrected: ['Sudhaar ho gaya', 'green'],
  explained: ['Samooh ne samjhaya', 'stone'],
}

/** Her words, spoken or typed, then sent. Used from an entry's sheet and from the VO step. */
function Words({ placeholder, button, speaker, listener, onSend }: {
  placeholder: string
  button: string
  speaker: Speaker
  listener: Listener | null
  onSend: (said: string) => Promise<void>
}) {
  const [said, setSaid] = useState('')
  const [listening, setListening] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function hear() {
    if (!listener) return
    const release = claimLocalMic()
    speaker.cancel()
    setListening(true)
    try {
      const heard = await listener.listen({ timeoutMs: 10000, onInterim: setSaid })
      if (heard.kind === 'heard') setSaid(wordsOf(heard.alternatives))
    } finally {
      setListening(false)
      release()
    }
  }

  async function send() {
    setBusy(true)
    setError(null)
    try {
      await onSend(said.trim())
      setSaid('')
    } catch (err) {
      setError(shown(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-2.5">
      <textarea value={said} rows={3} maxLength={500} onChange={(e) => setSaid(e.target.value)}
        placeholder={tt(placeholder)} className={inputClass} />
      <div className="flex gap-2.5">
        {listener && (
          <Button kind="secondary" icon={Mic} disabled={listening || busy} onClick={() => void hear()}>
            {listening ? tt('Sun rahi hoon…') : tt('Boliye')}
          </Button>
        )}
        <Button className="flex-1" icon={Send} disabled={!said.trim() || busy} onClick={() => void send()}>{tt(button)}</Button>
      </div>
      <ErrorNote>{error}</ErrorNote>
    </div>
  )
}

/** "Galat hai? Sudhaar maangiye", inside an entry's detail sheet. */
export function DisputeForm({ memberId, about, speaker, listener, onSent }: {
  memberId: Id
  about: string
  speaker: Speaker
  listener: Listener | null
  onSent?: () => void
}) {
  const [open, setOpen] = useState(false)
  const [sent, setSent] = useState<string | null>(null)

  if (sent) return <p className="rounded-xl bg-in-soft px-3 py-2 text-[0.9375rem] font-medium text-in">{tt(sent)}</p>
  if (!open) {
    return (
      <Button kind="secondary" icon={Flag} className="w-full" onClick={() => setOpen(true)}>{tt('Galat hai? Sudhaar maangiye')}</Button>
    )
  }
  return (
    <Card className="space-y-2.5 border-turmeric/60 bg-turmeric-soft">
      <div className="flex items-center justify-between gap-2">
        <p className="font-semibold text-ink">{tt('Kya galat hai? (')}{tt(about)})</p>
        <Button kind="ghost" icon={X} className="min-h-10 px-3" onClick={() => setOpen(false)}>{tt('Band')}</Button>
      </div>
      <Words placeholder={tt('Jaise: maine 200 jama kiye the, yahan 100 likha hai')} button="Samooh ko bhejiye"
        speaker={speaker} listener={listener}
        onSend={async (said) => {
          const r = await disputes.open(memberId, said)
          speaker.cancel()
          void speaker.speak(r.line)
          setSent(r.line.show)
          onSent?.()
        }} />
    </Card>
  )
}

export function Disputes({ me, speaker, listener, onBack }: {
  me: Me
  speaker: Speaker
  listener: Listener | null
  onBack: () => void
}) {
  const [rows, setRows] = useState<Dispute[] | null>(null)
  const [toVo, setToVo] = useState<Id | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [note, setNote] = useState<string | null>(null)
  const [version, setVersion] = useState(0)

  useEffect(() => {
    let alive = true
    if (me.member_id) {
      disputes.mine(me.member_id).then((r) => { if (alive) setRows(r) }, (e) => { if (alive) setError(shown(e)) })
    }
    return () => { alive = false }
  }, [me.member_id, version])

  return (
    <PhoneFrame title={tt('Meri shikayatein')} who={me.name} online={null} speaker={speaker} help={say('me_help_khata')}
      sayOnOpen={false} onBack={onBack}>
      {!me.member_id && <EmptyState icon={Flag} title={tt('Aap samooh ki sadasya nahi hain')} message="Shikayat sadasya apne hisaab ke baare mein karti hai." />}
      {me.member_id && !rows && !error && <LoadingState label={tt('Shikayatein aa rahi hain…')} />}
      {error && <ErrorState message={error} onRetry={() => { setError(null); setVersion((v) => v + 1) }} />}
      {me.member_id && (
        <Card className="space-y-2.5">
          <p className="font-semibold text-ink">{tt('Nayi shikayat')}</p>
          <DisputeForm memberId={me.member_id} about="mera hisaab" speaker={speaker} listener={listener}
            onSent={() => setVersion((v) => v + 1)} />
        </Card>
      )}
      {note && <p className="rounded-xl bg-in-soft px-3 py-2 text-[0.9375rem] font-medium text-in">{note}</p>}
      {rows && rows.length === 0 && <EmptyState icon={Flag} title={tt('Koi shikayat nahi')} message="Apne hisaab mein kuch galat lage to yahan ya entry par bataiye." />}
      {rows?.map((d) => {
        const [label, tone] = STATUS[d.status] ?? [d.status, 'stone']
        const mayEscalate = (d.status === 'open' || d.status === 'explained') && !d.escalated_to
        return (
          <Card key={d.id} className="space-y-2">
            <div className="flex items-start justify-between gap-2">
              <p className="min-w-0 text-[1rem] text-ink">“{d.said}”</p>
              <Badge tone={tone}>{tt(label)}</Badge>
            </div>
            {d.decision_said && <p className="text-[0.9375rem] text-ink-soft">{tt('Samooh:')} {d.decision_said}</p>}
            {d.escalated_to && <p className="text-[0.9375rem] text-ink-soft">{tt('VO ko bheji gayi')}{d.escalation_said ? `: “${d.escalation_said}”` : ''}</p>}
            {d.vo_advice && <p className="rounded-xl bg-sage/50 px-3 py-2 text-[0.9375rem] text-ink">{tt('VO ki salah:')} {tt(d.vo_advice)}</p>}
            {mayEscalate && toVo !== d.id && (
              <Button kind="ghost" icon={Forward} className="w-full" onClick={() => setToVo(d.id)}>{tt('VO ko bhejiye')}</Button>
            )}
            {toVo === d.id && (
              <Words placeholder={tt('Kyun VO ko bhejna chahti hain?')} button="VO ko bhejiye" speaker={speaker} listener={listener}
                onSend={async (said) => {
                  const r = await disputes.toVo(d.id, said)
                  speaker.cancel()
                  void speaker.speak(r.line)
                  setNote(r.line.show)
                  setToVo(null)
                  setVersion((v) => v + 1)
                }} />
            )}
          </Card>
        )
      })}
    </PhoneFrame>
  )
}
