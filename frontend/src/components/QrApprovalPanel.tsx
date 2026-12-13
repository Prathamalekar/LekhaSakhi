// The group phone's half of approvals by QR (S3, A5).
import { QrCode, ScanLine, Volume2 } from 'lucide-react'
import { useEffect, useReducer, useState } from 'react'
import { asker, askerStep } from '../flow/offlineApproval'
import * as qr from '../store/offlineApproval'
import { ApiError, type Id } from '../store/types'
import type { Speaker } from '../voice/types'
import { QrFrames } from './QrFrames'
import { Badge, Button, Card, ErrorNote } from './ui'
import { t as tt } from '../i18n'

const NOTE: Record<string, string> = { already: 'Inka jawab pehle hi mil gaya.' }

export function QrApprovalPanel({ meetingId, subject, speaker, startOpen, onDone, needed = 3 }: {
  meetingId: Id
  subject: qr.Subject
  speaker: Speaker
  startOpen: boolean
  onDone: () => void
  needed?: number
}) {
  const [opened, setOpened] = useState(startOpen)
  const [open, setOpen] = useState<qr.OpenAsk | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [s, send] = useReducer(askerStep, asker(needed))

  useEffect(() => {
    if (!opened) return
    let alive = true
    Promise.all([qr.askOffline(meetingId, subject), qr.offlineAnswers(meetingId, subject)])
      .then(([ask, said]) => {
        if (!alive) return
        setOpen(ask)
        send({ type: 'LOADED', ...said })
      })
      .catch((err) => { if (alive) setError(err instanceof ApiError ? err.show : 'QR nahi ban paaya.') })
    return () => { alive = false }
  }, [opened, meetingId, subject])

  useEffect(() => {
    if (s.effect === 'scan') {
      qr.scanQr('Padadhikari ke phone ka jawab QR camera ke saamne rakhiye')
        .then((frames) => send({ type: 'SCANNED', frames }))
        .catch((err) => {
          send({ type: 'CANCELLED' })
          if (!qr.wasCancelled(err)) setError(err instanceof ApiError ? err.show : 'Camera nahi khul paaya.')
        })
    } else if (s.effect === 'check' && open && s.scanned) {
      qr.takeAnswer(open, s.scanned)
        .then((r) => send({ type: 'CHECKED', ...r }))
        .catch((err) => send({ type: 'REFUSED', note: err instanceof ApiError ? err.show : 'Yeh jawab nahi chala.' }))
    }
  }, [s.effect, s.scanned, open])

  useEffect(() => {
    if (s.phase === 'done' && open) onDone()
  }, [s.phase, open, onDone])

  if (!opened) {
    return (
      <Card className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-[1rem] text-ink">{tt('Internet nahi hai? Padadhikari QR se manzoori de sakti hain.')}</p>
        <Button kind="secondary" icon={QrCode} onClick={() => setOpened(true)}>{tt('QR se manzoori')}</Button>
      </Card>
    )
  }

  return (
    <Card className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-[1.25rem] font-semibold text-ink">{tt('QR se manzoori')}</h2>
        <Badge tone={s.phase === 'done' ? 'green' : 'primary'}>
          {s.approved.length} / {s.needed} {tt('ne haan kaha · jaanch baaki')}
        </Badge>
      </div>
      {open && (
        <>
          <button
            type="button"
            className="flex w-full items-start justify-between gap-2 rounded-2xl bg-ivory p-3.5 text-left text-[1rem] font-medium text-ink border border-line"
            onClick={() => void speaker.speak(open.line)}
          >
            <span>{open.line.show}</span>
            <Volume2 className="mt-0.5 size-5 shrink-0 text-primary" aria-hidden />
          </button>
          <QrFrames frames={open.frames} label={tt('Manzoori ka QR')} />
          <ol className="list-decimal space-y-1.5 pl-6 text-[0.9375rem] text-ink-soft">
            <li>{tt('Padadhikari apne phone par “QR se manzoori” kholkar yeh QR scan karein.')}</li>
            <li>{tt('Woh sunkar haan ya nahi kahein aur angootha lagayein.')}</li>
            <li>{tt('Phir unke phone ka jawab QR yahan scan kijiye.')}</li>
          </ol>
          {s.rejected.length > 0 && <p className="font-medium text-out">{s.rejected.length} {tt('ne nahi kaha.')}</p>}
          {s.note && <p className="rounded-xl bg-turmeric-soft px-3 py-2 text-[0.9375rem] text-ink">{NOTE[s.note] ?? s.note}</p>}
          <Button icon={ScanLine} className="w-full" disabled={s.phase !== 'showing'} onClick={() => { setError(null); send({ type: 'SCAN' }) }}>
            {s.phase === 'checking' ? tt('Jaanch rahe hain…') : tt('Jawab scan kijiye')}
          </Button>
        </>
      )}
      <ErrorNote>{error}</ErrorNote>
    </Card>
  )
}
