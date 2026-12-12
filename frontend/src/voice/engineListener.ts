// A Listener over a phone's own speech recognizer (the prototype's A6: Android's SpeechRecognizer
// through store/speech.ts). Same contract as the browser listener: one utterance, up to five
// alternatives, a time limit; nothing it hears counts until it is read back and she says "haan".
import type { Alternative } from '../store/types'
import type { Heard, Listener } from './types'

export interface RecognitionEngine {
  /** Listen once. Resolves with what was heard, or an error name ("silence", "aborted", ...). */
  listen(onPartial: (text: string) => void): Promise<{ alternatives: Alternative[]; error?: string }>
  /** Ask for the result now (it still sends what it heard). */
  finish(): void
  /** Stop and drop the result. */
  stop(): void
}

/** Not errors: nothing was said, or we stopped it. */
const QUIET = new Set(['silence', 'aborted'])
const GRACE_MS = 2500

export function createEngineListener(engine: RecognitionEngine): Listener {
  return {
    listen({ timeoutMs, onInterim }) {
      return new Promise<Heard>((resolve) => {
        let partial = ''
        let settled = false
        const settle = (heard: Heard) => {
          if (settled) return
          settled = true
          clearTimeout(soft)
          clearTimeout(hard)
          resolve(heard)
        }
        const fromPartial = (): Heard =>
          partial.trim() ? { kind: 'heard', alternatives: [{ text: partial.trim(), confidence: 0 }] } : { kind: 'silence' }
        // At the time limit ask for the result; if none comes, keep what was shown and stop.
        const soft = setTimeout(() => engine.finish(), timeoutMs)
        const hard = setTimeout(() => { engine.stop(); settle(fromPartial()) }, timeoutMs + GRACE_MS)

        engine.listen((text) => { partial = text; onInterim?.(text) }).then((out) => {
          const alternatives = out.alternatives
            .map((a) => ({ text: a.text.trim(), confidence: a.confidence ?? 0 }))
            .filter((a) => a.text)
          if (alternatives.length) settle({ kind: 'heard', alternatives })
          else if (!out.error || QUIET.has(out.error)) settle(fromPartial())
          else settle({ kind: 'error', error: out.error })
        }, (err: unknown) => settle({ kind: 'error', error: err instanceof Error ? err.message : 'listen-failed' }))
      })
    },
    abort() {
      engine.stop()
    },
  }
}
