// Web Speech API in Hindi: interim text for the screen, up to 5 alternatives, a hard time limit.
// What we learned in voice-check.html: Chrome may stop itself after a pause, may never send an
// end event, and may split one sentence into several final pieces. All three are handled here.
import type { Alternative } from '../store/types'
import type { Heard, Listener } from './types'

interface RecAlternative { transcript: string; confidence: number }
interface RecResult { isFinal: boolean; length: number; [i: number]: RecAlternative }
interface RecEvent { resultIndex: number; results: { length: number; [i: number]: RecResult } }
interface Recognition {
  lang: string
  maxAlternatives: number
  interimResults: boolean
  continuous: boolean
  onresult: ((e: RecEvent) => void) | null
  onerror: ((e: { error: string }) => void) | null
  onend: (() => void) | null
  start(): void
  stop(): void
  abort(): void
}
type RecognitionCtor = new () => Recognition

function recognitionClass(): RecognitionCtor | null {
  const w = window as unknown as { SpeechRecognition?: RecognitionCtor; webkitSpeechRecognition?: RecognitionCtor }
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null
}

export function browserListenerAvailable(): boolean {
  return recognitionClass() !== null
}

function alternativesOf(result: RecResult): Alternative[] {
  const out: Alternative[] = []
  for (let i = 0; i < result.length; i++) {
    out.push({ text: result[i].transcript.trim(), confidence: result[i].confidence ?? 0 })
  }
  return out
}

export function createBrowserListener(lang = 'hi-IN'): Listener {
  const Ctor = recognitionClass()
  let current: Recognition | null = null

  return {
    listen({ timeoutMs, onInterim }) {
      return new Promise<Heard>((resolve) => {
        if (!Ctor) {
          resolve({ kind: 'error', error: 'not-supported' })
          return
        }
        const rec = new Ctor()
        rec.lang = lang
        rec.maxAlternatives = 5
        rec.interimResults = true
        rec.continuous = false
        current = rec

        const finals: Alternative[][] = []
        let interim = ''
        let error: string | null = null
        let settled = false

        const settle = (heard: Heard) => {
          if (settled) return
          settled = true
          clearTimeout(softLimit)
          clearTimeout(hardLimit)
          if (current === rec) current = null
          resolve(heard)
        }

        const finish = () => {
          if (finals.length) {
            // Several final pieces: keep the earlier pieces' best text in front of each last alternative.
            const prefix = finals.slice(0, -1).map((alts) => alts[0]?.text ?? '').join(' ')
            const last = finals[finals.length - 1]
            const alternatives = last
              .map((a) => ({ text: `${prefix} ${a.text}`.trim(), confidence: a.confidence }))
              .filter((a) => a.text)
            if (alternatives.length) return settle({ kind: 'heard', alternatives })
          }
          if (interim.trim()) return settle({ kind: 'heard', alternatives: [{ text: interim.trim(), confidence: 0 }] })
          if (error) return settle({ kind: 'error', error })
          settle({ kind: 'silence' })
        }

        rec.onresult = (event) => {
          interim = ''
          for (let i = event.resultIndex; i < event.results.length; i++) {
            const result = event.results[i]
            if (result.isFinal) finals.push(alternativesOf(result))
            else interim += result[0]?.transcript ?? ''
          }
          const shown = [...finals.map((a) => a[0]?.text ?? ''), interim].join(' ').trim()
          onInterim?.(shown)
        }
        // "no-speech" is silence and "aborted" is us stopping it: neither is an error.
        rec.onerror = (event) => {
          if (event.error !== 'no-speech' && event.error !== 'aborted') error = event.error
        }
        rec.onend = finish

        // At the time limit ask Chrome to stop (it still sends what it heard);
        // if it never answers, give up a moment later anyway.
        const softLimit = setTimeout(() => { try { rec.stop() } catch { /* already stopped */ } }, timeoutMs)
        const hardLimit = setTimeout(() => {
          try { rec.abort() } catch { /* already stopped */ }
          finish()
        }, timeoutMs + 2500)

        try {
          rec.start()
        } catch (err) {
          settle({ kind: 'error', error: err instanceof Error ? err.name : 'start-failed' })
        }
      })
    },

    abort() {
      if (current) {
        try { current.abort() } catch { /* already stopped */ }
      }
    },
  }
}
