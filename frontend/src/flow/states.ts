// The turn flow as data, from the guide's turn table: time limits, retry counts, and what each step listens for.
import type { Expect } from '../store/types'

/** How long the mic stays open for each kind of answer. */
export const LISTEN_MS: Record<Expect, number> = {
  amounts: 8000,
  one_amount: 8000,
  cash_count: 8000,
  yes_no: 5000,
  field: 5000,
  balance_question: 5000,
  notes_action: 5000,
  intent: 5000,
  member: 5000,
}

/** After this many failed tries the tile turns yellow ("needs recheck") and the bookkeeper moves on. */
export const MAX_TRIES = 3

/** Too noisy or silent this many times in a row: open the number keypad. */
export const NOISY_TO_KEYPAD = 2

/** The mic opens this long after the app stops speaking, so it never hears itself. */
export const MIC_DELAY_MS = 330

/**
 * Where the turn is.
 * ask            - asked for the amounts, waiting for a sentence with amounts
 * confirm_guess  - "मैंने शायद ___ सुना" or "यह रकम आम से अलग है": waiting for yes / no
 * readback       - read the pending entry back: waiting for yes (save) / no (correct)
 * which_field    - "कौन सी रकम गलत है?": waiting for बचत / किस्त / जुर्माना
 * correct_amount - "सही रकम बोलिए": waiting for one amount
 * keypad         - typing the amounts instead of speaking
 * done           - saved
 */
export type Mode = 'ask' | 'confirm_guess' | 'readback' | 'which_field' | 'correct_amount' | 'keypad' | 'done'

/** What the screen shows about the mic and speaker. Speaking and listening never overlap. */
export type Status = 'speaking' | 'listening' | 'thinking' | 'waiting' | 'finished'

export type Outcome = 'saved' | 'recheck' | 'cancelled'
