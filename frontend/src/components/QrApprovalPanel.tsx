// The group phone's half of approvals by QR (S3, A5): it shows the ask, each office bearer scans it
// on her own phone, hears it, touches her fingerprint and shows her answer, which this phone scans
// into its log. With three yeses the phone goes on ("manzoor, jaanch baaki"); the server checks
// every signature when the phone next syncs, and a bad one is refused there.
import { QrCode, ScanLine } from 'lucide-react'
import { useEffect, useReducer, useState } from 'react'
import { asker, askerStep } from '../flow/offlineApproval'
import * as qr from '../store/offlineApproval'
import { ApiError, type Id } from '../store/types'
import type { Speaker } from '../voice/types'
import { QrFrames } from './QrFrames'
import { Badge, Button, Card, ErrorNote } from './ui'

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
        <p className="text-lg text-stone-700">Internet nahi hai? Padadhikari QR se manzoori de sakti hain.</p>
        <Button kind="secondary" icon={QrCode} onClick={() => setOpened(true)}>QR se manzoori</Button>
      </Card>
    )
  }

  return (
    <Card className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-xl font-bold text-stone-900">QR se manzoori</h2>
        <Badge tone={s.phase === 'done' ? 'green' : 'sky'}>{s.approved.length} / {s.needed} ne haan kaha · jaanch baaki</Badge>
      </div>
      {open && (
        <>
          <button type="button" className="w-full text-left text-lg text-stone-800" onClick={() => void speaker.speak(open.line)}>{open.line.show}</button>
          <QrFrames frames={open.frames} label="Manzoori ka QR" />
          <ol className="list-decimal space-y-1 pl-6 text-stone-700">
            <li>Padadhikari apne phone par "QR se manzoori" kholkar yeh QR scan karein.</li>
            <li>Woh sunkar haan ya nahi kahein aur angootha lagayein.</li>
            <li>Phir unke phone ka jawab QR yahan scan kijiye.</li>
          </ol>
          {s.rejected.length > 0 && <p className="text-rose-700">{s.rejected.length} ne nahi kaha.</p>}
          {s.note && <p className="text-amber-800">{NOTE[s.note] ?? s.note}</p>}
          <Button icon={ScanLine} disabled={s.phase !== 'showing'} onClick={() => { setError(null); send({ type: 'SCAN' }) }}>
            {s.phase === 'checking' ? 'Jaanch rahe hain…' : 'Jawab scan kijiye'}
          </Button>
        </>
      )}
      <ErrorNote>{error}</ErrorNote>
    </Card>
  )
}
