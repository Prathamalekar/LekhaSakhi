// The read-back and her "haan": the server's line is spoken, then the phone listens for haan or nahi
// (the buttons work too). Nothing is kept before "haan".
import { Check, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import type { Line } from '../../store/types'
import { yesNo } from '../../voice/parse/intents'
import type { Listener, Speaker } from '../../voice/types'

export function HaanCard({ line, speaker, listener, onAnswer }: {
  line: Line
  speaker: Speaker
  listener: Listener | null
  onAnswer: (said: { text?: string; decision?: 'yes' | 'no' }) => Promise<void>
}) {
  const [busy, setBusy] = useState(false)

  async function send(said: { text?: string; decision?: 'yes' | 'no' }) {
    listener?.abort()
    setBusy(true)
    try {
      await onAnswer(said)
    } finally {
      setBusy(false)
    }
  }

  useEffect(() => {
    let alive = true
    void (async () => {
      speaker.cancel()
      await speaker.speak(line)
      if (!alive || !listener) return
      const heard = await listener.listen({ timeoutMs: 6000 })
      if (!alive || heard.kind !== 'heard') return
      const decision = heard.alternatives.map((a) => yesNo(a.text)).find(Boolean)
      if (decision) await send({ text: heard.alternatives[0].text, decision })
    })()
    return () => { alive = false; listener?.abort() }
    // Said once for this read-back.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [line.speak])

  return (
    <div className="space-y-3 rounded-2xl bg-amber-50 p-4 ring-2 ring-amber-300">
      <p lang="hi" className="text-xl font-semibold">{line.show}</p>
      <div className="grid grid-cols-2 gap-3">
        <button type="button" disabled={busy} onClick={() => void send({ decision: 'yes' })}
          className="flex min-h-14 items-center justify-center gap-2 rounded-xl bg-emerald-600 text-xl font-bold text-white disabled:opacity-50">
          <Check className="size-6" aria-hidden /> Haan
        </button>
        <button type="button" disabled={busy} onClick={() => void send({ decision: 'no' })}
          className="flex min-h-14 items-center justify-center gap-2 rounded-xl bg-rose-600 text-xl font-bold text-white disabled:opacity-50">
          <X className="size-6" aria-hidden /> Nahi
        </button>
      </div>
    </div>
  )
}
