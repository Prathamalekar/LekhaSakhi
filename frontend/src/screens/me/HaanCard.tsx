// Voice confirmation & read-back card (section 1, section 6):
// Reads the server's line aloud first (confirm disabled while speaking), then listens for haan/nahi
// while claiming the local mic so the bottom centre mic never listens simultaneously.
import { Check, Hourglass, Pencil, Volume2, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { claimLocalMic } from '../../design/sakhiUi'
import { shown, type Line } from '../../store/types'
import { yesNo } from '../../voice/parse/intents'
import type { Listener, Speaker } from '../../voice/types'
import { Waveform } from '../../components/Waveform'
import { ErrorNote } from '../../components/ui'
import { t as tt } from '../../i18n'

export function HaanCard({ line, speaker, listener, onAnswer, onEdit }: {
  line: Line
  speaker: Speaker
  listener: Listener | null
  onAnswer: (said: { text?: string; decision?: 'yes' | 'no' }) => Promise<void>
  onEdit?: () => Promise<void> | void
}) {
  const [speaking, setSpeaking] = useState(true)
  const [listening, setListening] = useState(false)
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)   // the server said no: she sees why, and may try again

  async function send(said: { text?: string; decision?: 'yes' | 'no' }) {
    listener?.abort()
    setListening(false)
    setBusy(true)
    setProblem(null)
    try {
      await onAnswer(said)
    } catch (err) {
      setProblem(shown(err))
    } finally {
      setBusy(false)
    }
  }

  async function handleEdit() {
    if (!onEdit) return
    listener?.abort()
    setListening(false)
    setBusy(true)
    setProblem(null)
    try {
      await onEdit()
    } catch (err) {
      setProblem(shown(err))
    } finally {
      setBusy(false)
    }
  }

  useEffect(() => {
    let alive = true
    let release: (() => void) | null = null
    void (async () => {
      setSpeaking(true)
      speaker.cancel()
      try {
        await speaker.speak(line)
      } finally {
        if (alive) setSpeaking(false)
      }
      if (!alive || !listener) return
      release = claimLocalMic()
      setListening(true)
      try {
        const heard = await listener.listen({ timeoutMs: 6000 })
        if (!alive) return
        setListening(false)
        release()
        release = null
        if (heard.kind !== 'heard') return
        const decision = heard.alternatives.map((a) => yesNo(a.text)).find(Boolean)
        if (decision) await send({ text: heard.alternatives[0].text, decision })
      } finally {
        if (alive) setListening(false)
        release?.()
        release = null
      }
    })()
    return () => {
      alive = false
      listener?.abort()
      release?.()
    }
    // Said once for this read-back.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [line.speak])

  const locked = busy || speaking

  return (
    <div className="animate-pop space-y-4 rounded-[1.25rem] border-2 border-turmeric bg-surface p-5 shadow-[var(--shadow-card)]">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="inline-flex items-center gap-1.5 rounded-full bg-turmeric-soft px-3 py-1 text-[0.875rem] font-semibold text-ink">
          <Hourglass className="size-4" aria-hidden />
          {speaking ? tt('Padh kar suna rahe hain…') : tt('Haan ka intezaar')}
        </span>
        {!speaking && (
          <button
            type="button"
            disabled={busy}
            onClick={() => { speaker.cancel(); void speaker.speak(line) }}
            className="inline-flex min-h-10 items-center gap-1 rounded-xl px-2.5 text-[0.875rem] font-semibold text-primary hover:bg-sage/50 disabled:opacity-50"
          >
            <Volume2 className="size-4" aria-hidden />
            <span>{tt('Phir suniye')}</span>
          </button>
        )}
      </div>

      <div className="space-y-1 rounded-2xl bg-ivory p-4 border border-line">
        <p className="text-[0.8125rem] font-semibold uppercase tracking-wide text-ink-soft">{tt('Maine suna')}</p>
        <p lang="hi" className="text-[1.25rem] font-semibold leading-snug text-ink">{line.show}</p>
        {line.speak && line.speak !== line.show && (
          <p lang="hi" className="text-[1rem] text-ink-soft">{line.speak}</p>
        )}
      </div>

      {listening && (
        <div className="flex items-center justify-center gap-3 rounded-2xl bg-turmeric-soft/70 px-4 py-2.5 text-[0.9375rem] font-semibold text-ink">
          <Waveform active size="sm" tone="primary" />
          <span>{tt('Sun rahi hoon… “Haan” ya “Nahi” boliye')}</span>
        </div>
      )}

      <div className="space-y-2.5">
        <button
          type="button"
          disabled={locked}
          onClick={() => void send({ decision: 'yes' })}
          className="flex min-h-[3.5rem] w-full items-center justify-center gap-2 rounded-2xl bg-primary px-5 text-[1.125rem] font-semibold text-surface shadow-[var(--shadow-card)] transition hover:bg-primary-deep disabled:cursor-not-allowed disabled:opacity-50"
        >
          <Check className="size-6" aria-hidden />
          <span>{tt('Haan, sahi hai')}</span>
        </button>

        <div className={`grid gap-2.5 ${onEdit ? 'grid-cols-2' : 'grid-cols-1'}`}>
          {onEdit && (
            <button
              type="button"
              disabled={locked}
              onClick={() => void handleEdit()}
              className="flex min-h-[3.25rem] items-center justify-center gap-2 rounded-2xl border border-line bg-surface px-4 text-[1rem] font-semibold text-ink transition hover:bg-sage/40 disabled:opacity-50"
            >
              <Pencil className="size-5" aria-hidden />
              <span>{tt('Badliye')}</span>
            </button>
          )}
          <button
            type="button"
            disabled={locked}
            onClick={() => void send({ decision: 'no' })}
            className="flex min-h-[3.25rem] items-center justify-center gap-2 rounded-2xl border border-out/30 bg-surface px-4 text-[1rem] font-semibold text-out transition hover:bg-out-soft disabled:opacity-50"
          >
            <X className="size-5" aria-hidden />
            <span>{tt('Radd karein')}</span>
          </button>
        </div>
      </div>

      <ErrorNote>{(problem && tt(problem))}</ErrorNote>

      <p className="text-center text-[0.875rem] text-ink-soft">
        {tt('Aapke “haan” ke bina kuch bhi darj nahi hota.')}
      </p>
    </div>
  )
}
