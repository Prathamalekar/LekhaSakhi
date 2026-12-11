// What the group's screens tell the Sakhi button (components/SakhiButton): which mic and speaker
// they use, whether the mic is busy (a turn, a recording), the meeting on screen, and how to reload
// balances after a drafted loan, withdrawal or deposit goes for signatures.
import { useSyncExternalStore } from 'react'
import type { Id } from '../store/types'
import type { Listener, Speaker } from './types'

export interface AssistantEnv {
  micBusy: boolean            // another part of the app is using the mic (a turn, recording)
  meetingId: Id | null
  listener: Listener | null
  speaker: Speaker | null
  onMoneyChanged: (() => void) | null
}

let env: AssistantEnv = { micBusy: false, meetingId: null, listener: null, speaker: null, onMoneyChanged: null }
const subscribers = new Set<() => void>()

export function setAssistant(patch: Partial<AssistantEnv>): void {
  env = { ...env, ...patch }
  subscribers.forEach((fn) => fn())
}

export function getAssistant(): AssistantEnv {
  return env
}

export function useAssistant(): AssistantEnv {
  return useSyncExternalStore(
    (fn) => { subscribers.add(fn); return () => { subscribers.delete(fn) } },
    () => env,
  )
}
