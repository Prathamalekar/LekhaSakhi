// One Listener and one Speaker interface, so engines swap without touching screens.
import type { Alternative, Line } from '../store/types'

export type Heard =
  | { kind: 'heard'; alternatives: Alternative[] }
  | { kind: 'silence' }
  | { kind: 'error'; error: string }

export interface Listener {
  /** Listen for one utterance. Resolves once, with what was heard, silence, or an error. */
  listen(options: { timeoutMs: number; onInterim?: (text: string) => void }): Promise<Heard>
  /** Stop listening now (used before the app speaks: listen or speak, never both). */
  abort(): void
}

export interface VoiceInfo {
  id: string           // the browser's voiceURI
  name: string         // e.g. "Google हिन्दी", "Lekha"
  lang: string
  local: boolean       // on-device (works offline) vs online
  recommended: boolean // the best-ranked Hindi voice
  selected: boolean    // the voice in use now
}

export interface Speaker {
  /** Speak a Devanagari line. Resolves when speech has ended. */
  speak(line: Line): Promise<void>
  cancel(): void
  /** The hi-IN voice in use, or null if the browser has none. */
  voiceName(): string | null
  /** Load the voice list (Chrome loads it late). */
  init(): Promise<void>
  /** Hindi voices, best first. */
  listVoices(): Promise<VoiceInfo[]>
  /** The bookkeeper's choice, or null for automatic (best ranked). */
  selectedVoiceId(): string | null
  setVoice(id: string | null): void
}
