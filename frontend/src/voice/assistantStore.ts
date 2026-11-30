// Shared state for the LekhaSakhi assistant dock: which mic/speaker to use, whether it may listen
// right now, and the conversation, kept across screens (AppShell remounts on every screen change).
import { useSyncExternalStore } from 'react'
import type { ActionAnswer, AskOut } from '../api/types'
import type { Listener, Speaker } from './types'

export interface ChatMessage {
  id: number
  role: 'user' | 'sakhi'
  text: string
  answer?: AskOut
  decided?: ActionAnswer['result']     // for a pending action: what happened to it
}

export interface AssistantEnv {
  enabled: boolean            // the dock is shown on this screen
  micBusy: boolean            // another part of the app is using the mic (a turn, recording)
  meetingId: number | null
  listener: Listener | null
  speaker: Speaker | null
  sampleName: string | null   // for the suggestion chips
  open: boolean
  messages: ChatMessage[]
  contextMemberId: number | null
  onMoneyChanged: (() => void) | null   // the app reloads balances after a loan, withdrawal or deposit
}

let env: AssistantEnv = {
  enabled: false, micBusy: false, meetingId: null, listener: null, speaker: null, sampleName: null,
  open: false, messages: [], contextMemberId: null, onMoneyChanged: null,
}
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
