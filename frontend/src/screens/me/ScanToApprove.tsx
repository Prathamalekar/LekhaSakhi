// Her phone, with no network (S3, A5): scan the group phone's ask, hear it, say haan or nahi (with a
// reason), touch her fingerprint, and show her answer for the group phone to scan. Her yes is a
// signature only she can make; the server checks it against the proposal when the group phone syncs.
import { Check, Fingerprint, RotateCcw, Volume2, X } from 'lucide-react'
import { useEffect, useReducer, useState } from 'react'
import { PhoneFrame } from '../../components/PhoneFrame'
import { QrFrames } from '../../components/QrFrames'
import { Button, Card, ErrorNote, inputClass } from '../../components/ui'
import { signer, signerStep } from '../../flow/offlineApproval'
import * as qr from '../../store/offlineApproval'
import { ApiError, type Me } from '../../store/types'
import { say } from '../../voice/readback'
import type { Speaker } from '../../voice/types'

const NOTE: Record<string, string> = {
  cancelled: 'Band kar diya.',
  reason_needed: 'Nahi ke saath kaaran boliye ya likhiye.',
}

const shownOf = (err: unknown, fallback: string) => (err instanceof ApiError ? err.show : fallback)

export function ScanToApprove({ me, speaker, onBack }: { me: Me; speaker: Speaker; onBack: () => void }) {
  const [s, send] = useReducer(signerStep, undefined, signer)
  const [ask, setAsk] = useState<qr.AskQr | null>(null)
  const [reason, setReason] = useState('')

  useEffect(() => {
    let alive = true
    if (s.effect === 'scan') {
      qr.scanQr('Samooh ke phone ka QR camera ke saamne rakhiye')
        .then(qr.readAskFrames)
        .then((read) => {
          if (!alive) return
          setAsk(read)
          send({ type: 'SCANNED', frames: [], line: { speak: read.speak, show: read.show } })
        })
        .catch((err) => {
          if (!alive) return
          send(qr.wasCancelled(err) ? { type: 'CANCELLED' } : { type: 'FAILED', note: shownOf(err, 'Yeh QR nahi padh paaye.') })
        })
    } else if (s.effect === 'speak' && s.line) {
      // Her "haan" counts only once the line was read out (or shown, if the phone has no Hindi voice).
      speaker.speak(s.line).catch(() => null).finally(() => { if (alive) send({ type: 'SPOKEN' }) })
    } else if (s.effect === 'sign' && ask && s.decision) {
      qr.answerAsk(ask, s.decision, s.reason)
        .then((frames) => { if (alive) send({ type: 'SIGNED', frames }) })
        .catch((err) => {
          if (!alive) return
          send(qr.wasCancelled(err) ? { type: 'CANCELLED' } : { type: 'FAILED', note: shownOf(err, 'Angootha nahi lag paaya.') })
        })
    }
    return () => { alive = false }
  }, [s.effect, s.line, s.decision, s.reason, ask, speaker])

  function again() {
    setAsk(null)
    setReason('')
    send({ type: 'AGAIN' })
  }

  return (
    <PhoneFrame title="QR se manzoori" who={me.name} online={null} speaker={speaker} help={say('me_help_approvals')}
      sayOnOpen={false} onBack={onBack}>
      <p className="text-stone-600">Bina internet: samooh ke phone ka QR scan kijiye.</p>

      {s.phase === 'scanning' && <Card><p className="text-lg text-stone-700">Camera khul raha hai…</p></Card>}

      {s.line && (s.phase === 'reading' || s.phase === 'deciding' || s.phase === 'signing') && (
        <Card className="space-y-4">
          <p className="text-2xl font-semibold leading-snug text-stone-900">{s.line.show}</p>
          <Button kind="ghost" icon={Volume2} disabled={s.phase !== 'deciding'} onClick={() => void speaker.speak(s.line!)}>Phir se suniye</Button>
          {s.phase === 'reading' && <p className="text-stone-500">Sunaaya ja raha hai…</p>}
          {s.phase === 'deciding' && (
            <div className="space-y-3">
              <Button kind="accent" icon={Check} className="w-full" onClick={() => send({ type: 'YES' })}>Haan, manzoor</Button>
              <form className="flex flex-col gap-2" onSubmit={(e) => { e.preventDefault(); send({ type: 'NO', reason }) }}>
                <input lang="hi" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Nahi ka kaaran"
                  className={inputClass} />
                <Button kind="secondary" type="submit" icon={X}>Nahi</Button>
              </form>
            </div>
          )}
          {s.phase === 'signing' && (
            <p className="flex items-center gap-2 text-lg text-sky-900"><Fingerprint className="size-6" aria-hidden /> Angootha lagaiye…</p>
          )}
        </Card>
      )}

      {s.phase === 'answering' && s.answer && (
        <Card className="space-y-3">
          <p className="text-lg text-stone-800">
            {s.decision === 'approve' ? 'Aapne haan kaha.' : 'Aapne nahi kaha.'} Ab samooh ka phone yeh QR scan kare.
          </p>
          <QrFrames frames={s.answer} label="Mera jawab" />
          <Button icon={Check} onClick={onBack}>Ho gaya</Button>
        </Card>
      )}

      {s.phase === 'failed' && (
        <Card className="space-y-3">
          <Button icon={RotateCcw} onClick={again}>Dobara scan kijiye</Button>
        </Card>
      )}

      <ErrorNote>{s.note ? NOTE[s.note] ?? s.note : null}</ErrorNote>
    </PhoneFrame>
  )
}
