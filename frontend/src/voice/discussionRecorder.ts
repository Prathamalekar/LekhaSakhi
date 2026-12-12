// Continuous hi-IN listening for open discussion (docs/NOTES_ARCHITECTURE.md, "Capturing what was said").
// Interim text is shown live; only final phrases are handed on. Chrome ends long sessions on its own,
// so we restart until stopped. pause() closes the mic while the app speaks; resume() reopens it.
import type { Alternative } from '../store/types'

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
  abort(): void
}
type Ctor = new () => Recognition

export type RecorderState = 'off' | 'listening' | 'paused' | 'error'

export interface DiscussionRecorder {
  start(): void
  stop(): void
  pause(): void
  resume(): void
  state(): RecorderState
}

export function createDiscussionRecorder(handlers: {
  onFinal: (alternatives: Alternative[]) => void
  onInterim?: (text: string) => void
  onState?: (state: RecorderState, error?: string) => void
}, lang = 'hi-IN'): DiscussionRecorder {
  const w = window as unknown as { SpeechRecognition?: Ctor; webkitSpeechRecognition?: Ctor }
  const RecognitionCtor = w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null
  let rec: Recognition | null = null
  let state: RecorderState = 'off'
  let failures = 0
  let restartTimer: ReturnType<typeof setTimeout> | undefined

  const set = (next: RecorderState, error?: string) => {
    state = next
    handlers.onState?.(next, error)
  }

  function open() {
    if (!RecognitionCtor) {
      set('error', 'not-supported')
      return
    }
    const r = new RecognitionCtor()
    r.lang = lang
    r.maxAlternatives = 3
    r.interimResults = true
    r.continuous = true
    r.onresult = (event) => {
      let interim = ''
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const result = event.results[i]
        if (result.isFinal) {
          const alternatives: Alternative[] = []
          for (let j = 0; j < result.length; j++) {
            const text = result[j].transcript.trim()
            if (text) alternatives.push({ text, confidence: result[j].confidence ?? 0 })
          }
          if (alternatives.length) {
            failures = 0
            handlers.onFinal(alternatives)
          }
        } else {
          interim += result[0]?.transcript ?? ''
        }
      }
      handlers.onInterim?.(interim.trim())
    }
    r.onerror = (event) => {
      if (event.error === 'not-allowed' || event.error === 'service-not-allowed' || event.error === 'audio-capture') {
        set('error', event.error)
      } else if (event.error !== 'no-speech' && event.error !== 'aborted') {
        failures += 1
      }
    }
    // Chrome stops continuous listening after a while or after silence: start again while recording.
    r.onend = () => {
      if (rec !== r) return
      rec = null
      handlers.onInterim?.('')
      if (state === 'listening') {
        if (failures > 5) return set('error', 'network')
        restartTimer = setTimeout(open, failures ? 1000 : 250)
      }
    }
    rec = r
    try {
      r.start()
    } catch {
      rec = null
      set('error', 'start-failed')
    }
  }

  function close() {
    clearTimeout(restartTimer)
    const r = rec
    rec = null
    if (r) {
      try { r.abort() } catch { /* already stopped */ }
    }
    handlers.onInterim?.('')
  }

  return {
    start() {
      if (state === 'listening') return
      failures = 0
      set('listening')
      open()
    },
    stop() {
      set('off')
      close()
    },
    pause() {
      if (state !== 'listening') return
      set('paused')
      close()
    },
    resume() {
      if (state !== 'paused') return
      set('listening')
      open()
    },
    state: () => state,
  }
}
