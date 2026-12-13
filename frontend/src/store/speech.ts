// Which voice the app speaks with: on Android the phone's own TextToSpeech (A6), on-device Hindi
// voices only; in the browser, the browser's voices.
import { ListenNative, SpeechNative } from '../native/plugins'
import { onAndroid } from '../native/platform'
import { createEngineListener, type RecognitionEngine } from '../voice/engineListener'
import { createEngineSpeaker, type SpeechEngine } from '../voice/engineSpeaker'
import { createBrowserSpeaker } from '../voice/speaker'
import type { Listener, Speaker } from '../voice/types'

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

/** The Android app (not a browser): her mic and permissions live in the phone's settings. */
export const onPhone = (): boolean => onAndroid()

/** No Hindi voice on the phone: open the engine's screen to download one (it works offline after). */
export function installHindiVoice(): Promise<void> {
  return onAndroid() ? SpeechNative.installVoice() : Promise.resolve()
}

/** Android's own speech recognizer in Hindi, preferring its on-device model (works offline with the pack). */
export const androidListen: RecognitionEngine = {
  async listen(onPartial) {
    const handle = await ListenNative.addListener('partial', (e) => onPartial(e.text))
    try {
      return await ListenNative.listen({ preferOffline: true })
    } finally {
      void handle.remove()
    }
  },
  finish() { void ListenNative.finish().catch(() => null) },
  stop() { void ListenNative.stop().catch(() => null) },
}

/** The phone's own listener on Android; null in a browser (the browser's own listener is used there). */
export function createPhoneListener(): Listener | null {
  return onAndroid() ? createEngineListener(androidListen) : null
}

export type ListeningPack = 'installed' | 'pending' | 'available' | 'unsupported' | 'unknown'

/** The phone's offline Hindi pack for listening (Android 13 and later); "unknown" elsewhere. */
export async function listeningPack(): Promise<ListeningPack> {
  if (!onAndroid()) return 'unknown'
  try {
    return (await ListenNative.offlinePack()).state
  } catch {
    return 'unknown'
  }
}

/** Ask the phone to download it: it does so itself, often later on Wi-Fi. `percent` gets progress. */
export async function downloadListeningPack(percent: (n: number) => void = () => undefined): Promise<ListeningPack> {
  if (!onAndroid()) return 'unknown'
  const handle = await ListenNative.addListener('packProgress', (e) => percent(e.percent))
  try {
    const { state } = await ListenNative.downloadOfflinePack()
    return state === 'installed' ? 'installed' : state === 'scheduled' ? 'pending' : await listeningPack()
  } finally {
    void handle.remove()
  }
}
