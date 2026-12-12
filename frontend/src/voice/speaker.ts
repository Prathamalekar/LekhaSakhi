// Speaks Devanagari through the browser's best Hindi voice, at her chosen rate (0.9 at first). Resolves when speech has ended.
//
// Which voice: Chrome lists the operating system's voices first (on a Mac that is the basic,
// robotic "Lekha"), and its own far more natural "Google हिन्दी" later. We rank them instead of taking
// the first: Google > Enhanced/Premium/Neural > online > on-device. The bookkeeper can choose another
// in Settings; the choice is remembered on this device.
//
// Safety net: "Google हिन्दी" needs internet. If it fails mid-meeting, the line is spoken again with the
// best on-device voice, and the app stays on that voice for the rest of the session.
// No Hindi voice at all: the line stays on screen in large text, a chime plays, and we wait to read it.
import type { Line } from '../store/types'
import { chime } from './chime'
import { speechRate } from './preferences'
import type { Speaker, VoiceInfo } from './types'

const PREF_KEY = 'lekhasakhi.voice'


const norm = (lang: string) => lang.toLowerCase().replace('_', '-')
const isHindi = (v: SpeechSynthesisVoice) => norm(v.lang).startsWith('hi')

/** Higher is better. Only the ranking matters. */
export function voiceScore(v: { name: string; lang: string; localService: boolean }): number {
  const name = v.name.toLowerCase()
  let score = 0
  if (name.includes('google')) score += 50
  if (/(enhanced|premium|neural|natural|wavenet|online)/.test(name)) score += 30
  if (!v.localService) score += 10
  if (norm(v.lang) === 'hi-in') score += 5
  return score
}

function savedChoice(): string | null {
  try { return localStorage.getItem(PREF_KEY) } catch { return null }
}

const wait = (ms: number) => new Promise<void>((r) => setTimeout(r, ms))

export function createBrowserSpeaker(): Speaker {
  const synth = 'speechSynthesis' in window ? window.speechSynthesis : null
  let voice: SpeechSynthesisVoice | null = null
  let chosenId: string | null = savedChoice()   // null = automatic (best ranked)
  let remoteFailed = false                      // an online voice failed this session: stay on-device
  let loading: Promise<void> | null = null

  const hindi = (): SpeechSynthesisVoice[] =>
    (synth ? synth.getVoices().filter(isHindi) : []).sort((a, b) => voiceScore(b) - voiceScore(a))

  function pick(): SpeechSynthesisVoice | null {
    const list = hindi()
    const usable = remoteFailed ? list.filter((v) => v.localService) : list
    return usable.find((v) => v.voiceURI === chosenId) ?? usable[0] ?? list[0] ?? null
  }

  function init(): Promise<void> {
    if (!synth) return Promise.resolve()
    loading ??= new Promise<void>((resolve) => {
      const take = () => {
        voice = pick()
        resolve()
      }
      if (synth.getVoices().length) return take()
      synth.addEventListener('voiceschanged', take, { once: true })
      setTimeout(take, 2000) // some browsers never fire voiceschanged
    })
    // Chrome adds its Google voices a moment after the system ones: re-rank when the list changes.
    synth.addEventListener('voiceschanged', () => { voice = pick() })
    return loading
  }

  function utter(line: Line, v: SpeechSynthesisVoice, estimate: number): Promise<'ok' | 'failed'> {
    return new Promise((resolve) => {
      const u = new SpeechSynthesisUtterance(line.speak)
      u.lang = 'hi-IN'
      u.voice = v
      u.rate = speechRate()
      let settled = false
      const done = (result: 'ok' | 'failed') => {
        if (settled) return
        settled = true
        clearTimeout(guard)
        resolve(result)
      }
      u.onend = () => done('ok')
      // "interrupted"/"canceled" mean we stopped it on purpose (listen-or-speak), not a failure.
      u.onerror = (e) => done(e.error === 'interrupted' || e.error === 'canceled' ? 'ok' : 'failed')
      // Chrome sometimes never fires onend: don't let the meeting hang on it.
      const guard = setTimeout(() => done('ok'), estimate * 2 + 3000)
      synth!.speak(u)
    })
  }

  return {
    init,
    voiceName: () => (voice ? `${voice.name} (${voice.lang})` : null),
    cancel: () => synth?.cancel(),

    async listVoices(): Promise<VoiceInfo[]> {
      await init()
      const best = hindi()[0]
      return hindi().map((v) => ({
        id: v.voiceURI, name: v.name, lang: v.lang, local: v.localService,
        recommended: v === best, selected: voice?.voiceURI === v.voiceURI,
      }))
    },

    selectedVoiceId: () => chosenId,

    setVoice(id: string | null) {
      chosenId = id
      try {
        if (id) localStorage.setItem(PREF_KEY, id)
        else localStorage.removeItem(PREF_KEY)
      } catch { /* private mode: keep it for this session only */ }
      remoteFailed = false
      voice = pick()
    },

    async speak(line: Line) {
      await init()
      // Roughly how long the line takes to say: a fallback when there's no voice or no end event.
      const estimate = Math.max(1500, line.speak.length * 85)
      voice = voice && (!remoteFailed || voice.localService) ? voice : pick()
      if (!synth || !voice) {
        chime('ok')
        await wait(estimate)
        return
      }
      synth.cancel()
      const result = await utter(line, voice, estimate)
      if (result === 'failed' && !voice.localService) {
        remoteFailed = true                     // e.g. "Google हिन्दी" offline: switch to the on-device voice
        const local = pick()
        if (local && local.localService) {
          voice = local
          await utter(line, local, estimate)
        }
      }
    },
  }
}
