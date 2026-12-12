// One proposal: what is being decided (read aloud first), a ring for each office bearer, and her
// fingerprint. The phone signs a challenge that carries the proposal's hash; the server checks it.
import { Check, CircleHelp, Fingerprint, Lock, Play, RotateCcw, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import * as approvals from '../store/approvals'
import { ApiError } from '../store/types'
import type { Line, Proposal } from '../store/types'
import { KIND_TITLE, phaseOf, rings, ROLE_LABEL, type Ring } from '../flow/approvals'
import { chime } from '../voice/chime'
import type { Speaker } from '../voice/types'
import { SpokenLine } from './SpokenLine'
import { Badge, Button, Card, ErrorNote, inputClass } from './ui'

const PHASE_BADGE = {
  signing: ['Manzoori chal rahi hai', 'sky'], held: ['Manzoor, ruka hua', 'amber'],
  done: ['Ho gaya ✓', 'green'], stopped: ['Ruk gaya', 'rose'],
} as const

const RING_LOOK: Record<Ring['state'], string> = {
  signed: 'bg-emerald-600 text-white ring-emerald-300',
  refused: 'bg-rose-600 text-white ring-rose-300',
  ready: 'bg-white text-emerald-800 ring-emerald-400 animate-pulse',
  blocked: 'bg-stone-100 text-stone-400 ring-stone-200',
}

function message(err: unknown): string {
  if (err instanceof ApiError || err instanceof approvals.PasskeyError) return err.show
  return 'Angootha nahi lag paaya. Dobara koshish kijiye.'
}

export function SignPanel({ proposal, speaker, onChange, speakFirst = true, title, only }: {
  proposal: Proposal
  speaker: Speaker
  onChange: (next: Proposal) => void
  speakFirst?: boolean
  title?: string
  /** On her own phone: only her ring can be signed; the others only show their state. */
  only?: string
}) {
  const p = proposal
  const [line, setLine] = useState<Line>(p.read_back)
  const [speaking, setSpeaking] = useState(speakFirst)
  const [busy, setBusy] = useState<string | null>(null)       // whose fingerprint is being asked for
  const [refusing, setRefusing] = useState<string | null>(null)
  const [reason, setReason] = useState('')
  const [error, setError] = useState<string | null>(null)
  const alive = useRef(true)
  const phase = phaseOf(p)

  async function say(l: Line) {
    setLine(l)
    setSpeaking(true)
    await speaker.speak(l)
    if (alive.current) setSpeaking(false)
  }

  useEffect(() => {
    alive.current = true
    if (speakFirst) void speaker.speak(p.read_back).then(() => { if (alive.current) setSpeaking(false) })
    return () => { alive.current = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  async function sign(personId: string, decision: 'approve' | 'reject') {
    speaker.cancel()
    setBusy(personId)
    setError(null)
    try {
      const next = await approvals.sign(p.id, personId, decision, decision === 'reject' ? reason.trim() : '')
      if (!alive.current) return
      chime(decision === 'approve' ? 'ok' : 'error')
      setRefusing(null)
      setReason('')
      onChange(next)
      void say(next.status_line)
    } catch (err) {
      if (!alive.current) return
      chime('error')
      setError(message(err))
      const spoken = err instanceof ApiError ? err.line() : null
      if (spoken) void say(spoken)
    } finally {
      if (alive.current) setBusy(null)
    }
  }

  async function why() {
    try { void say(await approvals.why(p.id)) } catch (err) { setError(message(err)) }
  }

  async function retry() {
    try { onChange(await approvals.retry(p.id)) } catch (err) { setError(message(err)) }
  }

  const [label, tone] = PHASE_BADGE[phase]
  const canPasskey = approvals.passkeysAvailable()

  return (
    <Card className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-xl font-bold text-stone-900">{title ?? KIND_TITLE[p.kind]}</h2>
        <Badge tone={tone}>{label}</Badge>
      </div>

      <SpokenLine line={line} speaking={speaking} />

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        {rings(p).map((r) => ({ ...r, state: only && r.personId !== only && r.state === 'ready' ? 'blocked' as const : r.state })).map((r) => (
          <div key={r.personId} className="flex flex-col items-center gap-2 rounded-2xl bg-stone-50 p-4 text-center ring-1 ring-stone-200">
            <span className={`flex size-16 items-center justify-center rounded-full ring-4 ${RING_LOOK[r.state]}`}>
              {r.state === 'signed' ? <Check className="size-8" aria-hidden />
                : r.state === 'refused' ? <X className="size-8" aria-hidden />
                : r.state === 'ready' ? <Fingerprint className="size-8" aria-hidden />
                : <Lock className="size-7" aria-hidden />}
            </span>
            <p className="text-lg font-bold text-stone-900">{r.name}</p>
            <p className="text-sm text-stone-500">{ROLE_LABEL[r.role]}{r.note ? ` · ${r.note}` : ''}</p>
            {r.state === 'ready' && refusing !== r.personId && (
              <div className="flex w-full flex-col gap-1.5">
                <Button kind="yes" icon={Fingerprint} disabled={busy !== null || !canPasskey} onClick={() => void sign(r.personId, 'approve')}>
                  {busy === r.personId ? 'Angootha…' : 'Haan, angootha'}
                </Button>
                <button type="button" disabled={busy !== null} onClick={() => { setRefusing(r.personId); setReason('') }}
                  className="text-sm font-medium text-rose-700 underline-offset-2 hover:underline disabled:opacity-50">Nahi, mana karein</button>
              </div>
            )}
            {r.state === 'ready' && refusing === r.personId && (
              <form className="flex w-full flex-col gap-1.5" onSubmit={(e) => { e.preventDefault(); void sign(r.personId, 'reject') }}>
                <input value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Kaaran (kyun nahi)"
                  className={`${inputClass} text-base`} />
                <Button kind="no" type="submit" icon={Fingerprint} disabled={busy !== null || !canPasskey}>Mana, angootha</Button>
                <button type="button" onClick={() => setRefusing(null)} className="text-sm text-stone-500">Wapas</button>
              </form>
            )}
          </div>
        ))}
      </div>

      {!canPasskey && phase === 'signing' && (
        <ErrorNote>Is browser mein angootha (passkey) nahi chalta. Chrome, Edge ya Safari mein localhost par kholiye.</ErrorNote>
      )}
      <ErrorNote>{error}</ErrorNote>

      <div className="flex flex-wrap gap-2">
        <Button kind="secondary" icon={RotateCcw} onClick={() => void say(p.read_back)}>Phir se suniye</Button>
        <Button kind="secondary" icon={CircleHelp} onClick={() => void why()}>Kyun?</Button>
        {phase !== 'signing' && <Button kind="ghost" onClick={() => void say(p.status_line)}>Sthiti suniye</Button>}
        {phase === 'held' && <Button icon={Play} onClick={() => void retry()}>Ab chalaaiye</Button>}
      </div>
    </Card>
  )
}
