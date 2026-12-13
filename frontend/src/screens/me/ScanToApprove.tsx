// Her phone, with no network (S3, A5): scan the group phone's ask, hear it, say haan or nahi
// (with a reason), touch her fingerprint, and show her answer QR for the group phone to scan.
import { Check, Fingerprint, QrCode, RotateCcw, Volume2, X } from 'lucide-react'
import { useEffect, useReducer, useState } from 'react'
import { PhoneFrame } from '../../components/PhoneFrame'
import { QrFrames } from '../../components/QrFrames'
import { SyncBadge } from '../../components/SyncBadge'
import { Button, Card, ErrorNote, inputClass } from '../../components/ui'
import { signer, signerStep } from '../../flow/offlineApproval'
import * as qr from '../../store/offlineApproval'
import { ApiError, type Me } from '../../store/types'
import { say } from '../../voice/readback'
import type { Speaker } from '../../voice/types'
import { t as tt } from '../../i18n'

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
    <PhoneFrame
      title={tt('QR se manzoori')}
      who={me.name}
      online={null}
      speaker={speaker}
      help={say('me_help_approvals')}
      sayOnOpen={false}
      onBack={onBack}
    >
      <div className="flex flex-wrap items-center gap-2">
        <SyncBadge state="saved_phone" />
        <p className="text-[0.9375rem] text-ink-soft">{tt('Bina internet: samooh ke phone ka QR scan kijiye.')}</p>
      </div>

      {s.phase === 'scanning' && (
        <Card className="flex items-center gap-3">
          <QrCode className="size-6 shrink-0 text-primary" aria-hidden />
          <p className="text-[1rem] font-medium text-ink">{tt('Camera khul raha hai…')}</p>
        </Card>
      )}

      {s.line && (s.phase === 'reading' || s.phase === 'deciding' || s.phase === 'signing') && (
        <Card className="space-y-4">
          <p className="text-[1.25rem] font-semibold leading-snug text-ink">{s.line.show}</p>
          <Button kind="secondary" icon={Volume2} disabled={s.phase !== 'deciding'} onClick={() => void speaker.speak(s.line!)}>
            {tt('Phir se suniye')}
          </Button>
          {s.phase === 'reading' && <p className="text-[0.9375rem] text-ink-soft">{tt('Sunaaya ja raha hai…')}</p>}
          {s.phase === 'deciding' && (
            <div className="space-y-3">
              <Button icon={Check} className="w-full" onClick={() => send({ type: 'YES' })}>{tt('Haan, manzoor')}</Button>
              <form className="flex flex-col gap-2.5" onSubmit={(e) => { e.preventDefault(); send({ type: 'NO', reason }) }}>
                <input
                  lang="hi"
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  placeholder={tt('Nahi ka kaaran')}
                  className={inputClass}
                />
                <Button kind="danger" type="submit" icon={X}>{tt('Nahi, mana karein')}</Button>
              </form>
            </div>
          )}
          {s.phase === 'signing' && (
            <p className="flex items-center gap-2.5 rounded-2xl bg-sage px-4 py-3 text-[1rem] font-semibold text-primary-deep">
              <Fingerprint className="size-6 shrink-0" aria-hidden />
              <span>{tt('Angootha lagaiye…')}</span>
            </p>
          )}
        </Card>
      )}

      {s.phase === 'answering' && s.answer && (
        <Card className="space-y-4">
          <p className="text-[1.0625rem] font-semibold text-ink">
            {s.decision === 'approve' ? tt('Aapne haan kaha.') : tt('Aapne nahi kaha.')} {tt('Ab samooh ka phone yeh QR scan kare.')}
          </p>
          <QrFrames frames={s.answer} label={tt('Mera jawab')} />
          <Button icon={Check} className="w-full" onClick={onBack}>{tt('Ho gaya')}</Button>
        </Card>
      )}

      {s.phase === 'failed' && (
        <Card className="space-y-3">
          <Button icon={RotateCcw} className="w-full" onClick={again}>{tt('Dobara scan kijiye')}</Button>
        </Card>
      )}

      <ErrorNote>{s.note ? NOTE[s.note] ?? s.note : null}</ErrorNote>
    </PhoneFrame>
  )
}
