// Between the one Sakhi button (on every screen) and whichever app is showing: "kholo" puts a place
// here and the app that knows it opens it; a screen's own mic button opens Sakhi to listen.
import { useSyncExternalStore } from 'react'
import type { Place } from '../flow/route'

export interface Opening {
  place: Place
  amount: number | null
  said: string | null      // her sentence, for a meeting step to read itself ("Geeta nahi aayi")
  n: number               // a new number each time, so asking for the same place twice opens it again
}

export interface Bus {
  opening: Opening | null
  sheet: { open: boolean; listen: boolean; n: number }
}

let bus: Bus = { opening: null, sheet: { open: false, listen: false, n: 0 } }
const subscribers = new Set<() => void>()
const tell = () => subscribers.forEach((fn) => fn())

let count = 0

export function openPlace(place: Place, amount: number | null = null, said: string | null = null): void {
  count += 1
  bus = { ...bus, opening: { place, amount, said, n: count } }
  tell()
}

/** The app opened it: clear it so a re-render does not open it again. */
export function opened(n: number): void {
  if (bus.opening?.n !== n) return
  bus = { ...bus, opening: null }
  tell()
}

/** A screen's mic: open Sakhi, listening at once. */
export function askSakhi(listen = true): void {
  bus = { ...bus, sheet: { open: true, listen, n: bus.sheet.n + 1 } }
  tell()
}

export function closeSakhi(): void {
  bus = { ...bus, sheet: { ...bus.sheet, open: false, listen: false } }
  tell()
}

export function sakhiState(): Bus {
  return bus
}

export function useSakhiBus(): Bus {
  return useSyncExternalStore((fn) => { subscribers.add(fn); return () => { subscribers.delete(fn) } }, () => bus)
}

/** Each app: open the places it knows when Sakhi asks for one. */
export function takeOpening(known: readonly Place[], current: Opening | null, open: (o: Opening) => void): void {
  if (current && known.includes(current.place)) {
    opened(current.n)
    open(current)
  }
}
