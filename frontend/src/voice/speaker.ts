// Speaks Devanagari through the browser's hi-IN voice, at rate 0.9. Resolves when speech has ended.
// No Hindi voice: the line stays on screen in large text, a chime plays, and we wait long enough to read it.
import type { Line } from '../api/types'
import { chime } from './chime'
import type { Speaker } from './types'

function pickHindiVoice(voices: SpeechSynthesisVoice[]): SpeechSynthesisVoice | null {
  const norm = (lang: string) => lang.toLowerCase().replace('_', '-')
  return voices.find((v) => norm(v.lang) === 'hi-in') ?? voices.find((v) => norm(v.lang).startsWith('hi')) ?? null
}

const wait = (ms: number) => new Promise<void>((r) => setTimeout(r, ms))

export function createBrowserSpeaker(): Speaker {
  const synth = 'speechSynthesis' in window ? window.speechSynthesis : null
  let voice: SpeechSynthesisVoice | null = null
  let loading: Promise<void> | null = null

  function init(): Promise<void> {
    if (!synth) return Promise.resolve()
    loading ??= new Promise<void>((resolve) => {
      const take = () => {
        voice = pickHindiVoice(synth.getVoices())
        resolve()
      }
      if (synth.getVoices().length) return take()
      synth.addEventListener('voiceschanged', take, { once: true })
      setTimeout(take, 2000) // some browsers never fire voiceschanged
    })
    return loading
  }

  return {
    init,
    voiceName: () => (voice ? `${voice.name} (${voice.lang})` : null),
    cancel: () => synth?.cancel(),

    async speak(line: Line) {
      await init()
      // Roughly how long the line takes to say: used as a fallback when no voice or no end event.
      const estimate = Math.max(1500, line.speak.length * 85)
      if (!synth || !voice) {
        chime('ok')
        await wait(estimate)
        return
      }
      synth.cancel()
      await new Promise<void>((resolve) => {
        const utterance = new SpeechSynthesisUtterance(line.speak)
        utterance.lang = 'hi-IN'
        utterance.voice = voice
        utterance.rate = 0.9
        const done = () => {
          clearTimeout(guard)
          resolve()
        }
        utterance.onend = done
        utterance.onerror = done
        // Chrome sometimes never fires onend: don't let the meeting hang on it.
        const guard = setTimeout(done, estimate * 2 + 3000)
        synth.speak(utterance)
      })
    },
  }
}
