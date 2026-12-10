// Which voice the app speaks with: on Android the phone's own TextToSpeech (A6), on-device Hindi
// voices only; in the browser, the browser's voices.
import { SpeechNative } from '../native/plugins'
import { onAndroid } from '../native/platform'
import { createEngineSpeaker, type SpeechEngine } from '../voice/engineSpeaker'
import { createBrowserSpeaker } from '../voice/speaker'
import type { Speaker } from '../voice/types'

export const androidSpeech: SpeechEngine = {
  async voices() {
    const out = await SpeechNative.voices()
    return out.ready ? out.voices : []
  },
  async speak(text, voice, rate) {
    await SpeechNative.speak({ text, voice, rate })
  },
  stop() {
    void SpeechNative.stop().catch(() => null)
  },
}

/** A voice name for the settings list: "Hindi 1 (best)" reads better than an engine's id. */
const label = (v: { id: string }) => v.id.replace(/^hi-in-x-/i, 'Hindi ').replace(/-(local|network)$/i, '')

export function createSpeaker(): Speaker {
  return onAndroid() ? createEngineSpeaker(androidSpeech, { label }) : createBrowserSpeaker()
}

export const canInstallVoice = (): boolean => onAndroid()

/** No Hindi voice on the phone: open the engine's screen to download one (it works offline after). */
export function installHindiVoice(): Promise<void> {
  return onAndroid() ? SpeechNative.installVoice() : Promise.resolve()
}
