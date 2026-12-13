// One spoken question at a step of the meeting: Sakhi says it, listens, and hands what was heard to
// the screen. The screen answers with null (understood: it moves on) or the next line to say (what
// was missing), and Sakhi asks again, up to three times. She can always tap instead.
import { Mic } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { claimLocalMic } from '../design/sakhiUi'
import type { Line } from '../store/types'
import type { Listener, Speaker } from '../voice/types'
import { SpokenLine } from './SpokenLine'
import { Button } from './ui'
import { Waveform } from './Waveform'
import { t as tt } from '../i18n'

const TRIES = 3

export function VoiceAsk({ prompt, speaker, listener, onHeard, autoStart = false, said, label = 'Bolkar bataiye' }: {
  prompt: Line
  speaker: Speaker
  listener: Listener | null
  /** What was heard (best guess first). Null: understood. A line: say it and listen again. */
  onHeard: (texts: string[]) => Line | null | Promise<Line | null>
  autoStart?: boolean
  /** What she already said to Sakhi: read first, so she is asked only for what was missing. */
  said?: string
  label?: string
}) {
  const [line, setLine] = useState<Line>(prompt)
  const [listening, setListening] = useState(false)
  const [busy, setBusy] = useState(false)
  const alive = useRef(true)

  async function ask(first: Line) {
    if (!listener || busy) return
    setBusy(true)
    let say: Line | null = first
    try {
      for (let i = 0; i < TRIES && say && alive.current; i++) {
        setLine(say)
        speaker.cancel()
        await speaker.speak(say)
        if (!alive.current) return
        const release = claimLocalMic()
        setListening(true)
        let heard
        try {
          heard = await listener.listen({ timeoutMs: 8000 })
        } finally {
          release()
          if (alive.current) setListening(false)
        }
        if (!alive.current) return
        const texts = heard.kind === 'heard' ? heard.alternatives.map((a) => a.text).filter(Boolean) : []
        say = texts.length ? await onHeard(texts) : first
      }
    } finally {
      if (alive.current) setBusy(false)
    }
  }

  /** Her sentence from Sakhi: understood, the screen moves on; else ask only for what is missing. */
  async function take(text: string) {
    const next = await onHeard([text])
    if (next && alive.current) {
      if (listener) await ask(next)
      else setLine(next)
    }
  }

  useEffect(() => {
    alive.current = true
    const start = said ? window.setTimeout(() => void take(said), 0)
      : autoStart && listener ? window.setTimeout(() => void ask(prompt), 0) : 0
    return () => { alive.current = false; window.clearTimeout(start); listener?.abort(); speaker.cancel() }
    // once, when the step opens
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  return (
    <div className="space-y-2.5">
      <SpokenLine line={line} speaking={busy && !listening} />
      {listening ? (
        <div className="flex items-center justify-center gap-2 rounded-2xl bg-primary/10 py-3 text-primary">
          <Waveform size="sm" /> <span className="font-semibold">{tt('Sun rahi hoon…')}</span>
        </div>
      ) : (
        <Button icon={Mic} className="w-full" disabled={!listener || busy} onClick={() => void ask(prompt)}>{tt(label)}</Button>
      )}
    </div>
  )
}
