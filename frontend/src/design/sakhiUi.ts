// UI state bridge connecting SakhiButton with the single fixed centre mic in BottomBar.
// Pure in-memory store (no I/O, no API calls), so voice/ and store/ stay untouched.
import { useSyncExternalStore } from 'react'

export type SakhiVisualStatus = 'idle' | 'listening' | 'thinking' | 'speaking'

export interface SakhiUiState {
  status: SakhiVisualStatus
  open: boolean
  offline: boolean
  localMicBusy: number
  stop: (() => void) | null
}

let state: SakhiUiState = {
  status: 'idle',
  open: false,
  offline: typeof navigator !== 'undefined' && navigator.onLine === false,
  localMicBusy: 0,
  stop: null,
}

const listeners = new Set<() => void>()
const emit = () => listeners.forEach((fn) => fn())

if (typeof window !== 'undefined') {
  window.addEventListener('online', () => {
    if (state.offline) { state = { ...state, offline: false }; emit() }
  })
  window.addEventListener('offline', () => {
    if (!state.offline) { state = { ...state, offline: true }; emit() }
  })
}

export function setSakhiUi(patch: Partial<Omit<SakhiUiState, 'localMicBusy'>>): void {
  state = { ...state, ...patch }
  emit()
}

/** Claim/release the microphone for a task-level listener (HaanCard, LoanAsk) so two mics never listen together. */
export function claimLocalMic(): () => void {
  state = { ...state, localMicBusy: state.localMicBusy + 1 }
  emit()
  let released = false
  return () => {
    if (released) return
    released = true
    state = { ...state, localMicBusy: Math.max(0, state.localMicBusy - 1) }
    emit()
  }
}

export function useSakhiUi(): SakhiUiState {
  return useSyncExternalStore(
    (fn) => { listeners.add(fn); return () => { listeners.delete(fn) } },
    () => state,
  )
}
