// One Listener and one Speaker interface, so engines swap without touching screens.
import type { Alternative, Line } from '../api/types'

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

export interface Speaker {
  /** Speak a Devanagari line. Resolves when speech has ended. */
  speak(line: Line): Promise<void>
  cancel(): void
  /** The hi-IN voice in use, or null if the browser has none. */
  voiceName(): string | null
  /** Load the voice list (Chrome loads it late). */
  init(): Promise<void>
}
