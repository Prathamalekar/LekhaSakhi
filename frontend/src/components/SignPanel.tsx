// One proposal: read aloud first, three rings with names filling as office bearers sign,
// and fingerprint confirmation.
import { Check, CircleHelp, Fingerprint, Lock, Play, RotateCcw, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { KIND_TITLE, phaseOf, rings, ROLE_LABEL, type Ring } from '../flow/approvals'
import * as approvals from '../store/approvals'
import type { Line, Proposal } from '../store/types'
import { ApiError } from '../store/types'
import { claimLocalMic } from '../design/sakhiUi'
import { chime } from '../voice/chime'
import { yesNo } from '../voice/parse/intents'
import { say as phrase } from '../voice/readback'
import type { Listener, Speaker } from '../voice/types'
import { SpokenLine } from './SpokenLine'
import { Badge, Button, Card, ErrorNote, inputClass, type BadgeTone } from './ui'
import { t as tt } from '../i18n'

const PHASE_BADGE: Record<'signing' | 'held' | 'done' | 'stopped', [string, BadgeTone]> = {
  signing: ['Manzoori chal rahi hai', 'primary'],
  held: ['Manzoor, ruka hua', 'amber'],
  done: ['Ho gaya ✓', 'green'],
  stopped: ['Ruk gaya', 'rose'],
}

const RING_LOOK: Record<Ring['state'], string> = {
  signed: 'bg-in text-surface ring-in-soft',
  refused: 'bg-out text-surface ring-out-soft',
  ready: 'bg-surface text-primary ring-turmeric animate-pulse',
  blocked: 'bg-ivory text-ink-soft ring-line',
}

function message(err: unknown): string {
  if (err instanceof ApiError || err instanceof approvals.PasskeyError) return err.show
  return 'Angootha nahi lag paaya. Dobara koshish kijiye.'
}

export function SignPanel({ proposal, speaker, listener = null, onChange, speakFirst = true, title, only }: {
  proposal: Proposal
  speaker: Speaker
  /** With a mic: Sakhi asks each office bearer by name, and her "haan" opens the thumb prompt. */
  listener?: Listener | null
  onChange: (next: Proposal) => void
  speakFirst?: boolean
  title?: string
  only?: string
}) {
  const p = proposal
  const [line, setLine] = useState<Line>(p.read_back)
  const [speaking, setSpeaking] = useState(speakFirst)
  const [busy, setBusy] = useState<string | null>(null)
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

  // Voice: the next office bearer who can sign is asked by name; "haan" brings her thumb prompt.
  const nextReady = rings(p).find((r) => r.state === 'ready' && (!only || r.personId === only))
  const asked = useRef<string | null>(null)
  useEffect(() => {
    if (!listener || !nextReady || speaking || busy || refusing || asked.current === nextReady.personId) return
    asked.current = nextReady.personId
    let live = true
    void (async () => {
      const ask = phrase('vm_approve_ask', { name: [nextReady.nameHi, nextReady.name] })
      await say(ask)
      if (!live || !alive.current) return
      const release = claimLocalMic()
      let heard
      try { heard = await listener.listen({ timeoutMs: 8000 }) } finally { release() }
      if (!live || !alive.current || heard.kind !== 'heard') return
      const decision = heard.alternatives.map((a) => yesNo(a.text)).find(Boolean)
      if (decision === 'yes') {
        await say(phrase('vm_approve_thumb'))
        if (live && alive.current) await sign(nextReady.personId, 'approve')
      } else if (decision === 'no') {
        setRefusing(nextReady.personId)
      }
    })()
    return () => { live = false; listener.abort() }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [listener, nextReady?.personId, speaking, busy, refusing])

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
        <h2 className="text-[1.25rem] font-semibold text-ink">{tt(title ?? KIND_TITLE[p.kind] ?? p.kind)}</h2>
        <Badge tone={tone}>{tt(label)}</Badge>
      </div>

      <SpokenLine line={line} speaking={speaking} />

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        {rings(p)
          .map((r) => ({ ...r, state: only && r.personId !== only && r.state === 'ready' ? ('blocked' as const) : r.state }))
          .map((r) => (
            <div key={r.personId} className="flex flex-col items-center gap-2.5 rounded-2xl border border-line bg-ivory/75 p-4 text-center">
              <span className={`flex size-16 items-center justify-center rounded-full ring-4 transition ${RING_LOOK[r.state]}`}>
                {r.state === 'signed' ? (
                  <Check className="size-8" aria-hidden />
                ) : r.state === 'refused' ? (
                  <X className="size-8" aria-hidden />
                ) : r.state === 'ready' ? (
                  <Fingerprint className="size-8" aria-hidden />
                ) : (
                  <Lock className="size-7" aria-hidden />
                )}
              </span>
              <p className="text-[1.0625rem] font-semibold text-ink">{r.name}</p>
              <p className="text-[0.875rem] text-ink-soft">
                {tt(ROLE_LABEL[r.role] ?? r.role)}{r.note ? ` · ${r.note}` : ''}
              </p>

              {r.state === 'ready' && refusing !== r.personId && (
                <div className="flex w-full flex-col gap-2 pt-1">
                  <Button
                    kind="yes"
                    icon={Fingerprint}
                    disabled={busy !== null || !canPasskey}
                    onClick={() => void sign(r.personId, 'approve')}
                  >
                    {busy === r.personId ? tt('Angootha…') : tt('Haan, angootha')}
                  </Button>
                  <button
                    type="button"
                    disabled={busy !== null}
                    onClick={() => { setRefusing(r.personId); setReason('') }}
                    className="min-h-11 rounded-xl text-[0.9375rem] font-semibold text-out hover:bg-out-soft disabled:opacity-50"
                  >
                    {tt('Nahi, mana karein')}
                  </button>
                </div>
              )}

              {r.state === 'ready' && refusing === r.personId && (
                <form className="flex w-full flex-col gap-2 pt-1" onSubmit={(e) => { e.preventDefault(); void sign(r.personId, 'reject') }}>
                  <input
                    value={reason}
                    onChange={(e) => setReason(e.target.value)}
                    placeholder={tt('Kaaran (kyun nahi)')}
                    className={inputClass}
                  />
                  <Button kind="no" type="submit" icon={Fingerprint} disabled={busy !== null || !canPasskey}>
                    {tt('Mana, angootha')}
                  </Button>
                  <button
                    type="button"
                    onClick={() => setRefusing(null)}
                    className="min-h-10 rounded-xl text-[0.9375rem] font-medium text-ink-soft hover:bg-sage/40"
                  >
                    {tt('Wapas')}
                  </button>
                </form>
              )}
            </div>
          ))}
      </div>

      {!canPasskey && phase === 'signing' && (
        <ErrorNote>{tt('Is browser mein angootha (passkey) nahi chalta. Chrome, Edge ya Safari mein localhost par kholiye.')}</ErrorNote>
      )}
      <ErrorNote>{error}</ErrorNote>

      <div className="flex flex-wrap gap-2">
        <Button kind="secondary" icon={RotateCcw} onClick={() => void say(p.read_back)}>{tt('Phir se suniye')}</Button>
        <Button kind="secondary" icon={CircleHelp} onClick={() => void why()}>{tt('Kyun?')}</Button>
        {phase !== 'signing' && <Button kind="ghost" onClick={() => void say(p.status_line)}>{tt('Sthiti suniye')}</Button>}
        {phase === 'held' && <Button icon={Play} onClick={() => void retry()}>{tt('Ab chalaaiye')}</Button>}
      </div>
    </Card>
  )
}
