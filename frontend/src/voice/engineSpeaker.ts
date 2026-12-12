// A Speaker over a phone's own speech engine (A6: Android TextToSpeech through store/speech.ts).
// Only on-device Hindi voices are listed, so a line with her balance never leaves the phone.
// No Hindi voice: the line stays on screen, a chime plays, and we wait about as long as it takes
// to read, as the browser speaker does.
import type { Line } from '../store/types'
import { chime } from './chime'
import { speechRate } from './preferences'
import type { Speaker, VoiceInfo } from './types'

export interface EngineVoice {
  id: string
  lang: string
  /** Android's 100 (very low) to 500 (very high). */
  quality: number
}

export interface SpeechEngine {
  voices(): Promise<EngineVoice[]>
  /** Resolves when the line ends, or when it was stopped. */
  speak(text: string, voiceId: string, rate: number): Promise<void>
  stop(): void
}

const PREF_KEY = 'lekhasakhi.voice'

const wait = (ms: number) => new Promise<void>((r) => setTimeout(r, ms))

/** Best first: India's Hindi, then the engine's quality. */
const rank = (a: EngineVoice, b: EngineVoice) =>
  Number(b.lang.toLowerCase() === 'hi-in') - Number(a.lang.toLowerCase() === 'hi-in') || b.quality - a.quality

function saved(): string | null {
  try { return localStorage.getItem(PREF_KEY) } catch { return null }
}

export function createEngineSpeaker(engine: SpeechEngine, opts: { label?: (v: EngineVoice) => string } = {}): Speaker {
  let list: EngineVoice[] = []
  let chosenId = saved()
  let loading: Promise<void> | null = null
  const label = opts.label ?? ((v: EngineVoice) => v.id)

  const pick = (): EngineVoice | null => list.find((v) => v.id === chosenId) ?? list[0] ?? null

  function init(): Promise<void> {
    loading ??= engine.voices().then((vs) => { list = [...vs].sort(rank) }, () => { list = [] })
    return loading
  }

  return {
    init,
    voiceName: () => {
      const v = pick()
      return v ? `${label(v)} (${v.lang})` : null
    },
    cancel: () => engine.stop(),

    async listVoices(): Promise<VoiceInfo[]> {
      await init()
      const now = pick()
      return list.map((v, i) => ({
        id: v.id, name: label(v), lang: v.lang, local: true, recommended: i === 0, selected: v.id === now?.id,
      }))
    },

    selectedVoiceId: () => chosenId,

    setVoice(id: string | null) {
      chosenId = id
      try {
        if (id) localStorage.setItem(PREF_KEY, id)
        else localStorage.removeItem(PREF_KEY)
      } catch { /* kept for this session only */ }
    },

    async speak(line: Line) {
      await init()
      const voice = pick()
      const estimate = Math.max(1500, line.speak.length * 85)
      if (!voice) {
        chime('ok')
        await wait(estimate)
        return
      }
      // An engine that never says it finished must not hold her "haan" back: stop waiting after
      // twice the time the line takes, as the browser speaker does.
      let timer: ReturnType<typeof setTimeout> | undefined
      const guard = new Promise<void>((r) => { timer = setTimeout(r, estimate * 2 + 3000) })
      try {
        await Promise.race([engine.speak(line.speak, voice.id, speechRate()), guard])
      } catch {
        chime('ok')                       // the engine failed: the line is on screen
      } finally {
        clearTimeout(timer)
      }
    },
  }
}
