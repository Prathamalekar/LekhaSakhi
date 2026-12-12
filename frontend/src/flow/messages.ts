// Message choices on the screen: the hours she may pick (outside quiet hours, 21:00 to 08:00, as
// the server's notify.preferences says) and how each reads.
import type { MessageChannel } from '../store/types'

export const QUIET_FROM = 21
export const QUIET_UNTIL = 8
export const REMIND_HOURS: number[] = Array.from({ length: QUIET_FROM - QUIET_UNTIL }, (_, i) => QUIET_UNTIL + i)

export const CHANNELS: [MessageChannel, string][] = [
  ['whatsapp', 'Likha hua'],
  ['voice_note', 'Awaaz wala'],
  ['none', 'Koi nahi'],
]

/** 8 -> "Subah 8 baje"; 13 -> "Dopahar 1 baje"; 18 -> "Shaam 6 baje" (as the server's notify_hour_*). */
export function hourLabel(hour: number): string {
  const part = hour < 12 ? 'Subah' : hour < 16 ? 'Dopahar' : 'Shaam'
  return `${part} ${hour <= 12 ? hour : hour - 12} baje`
}

/** What she said: the first non-empty thing the listener heard, for the server's rules. */
export function wordsOf(alternatives: { text: string }[]): string {
  return alternatives.map((a) => a.text.trim()).filter(Boolean)[0] ?? ''
}
