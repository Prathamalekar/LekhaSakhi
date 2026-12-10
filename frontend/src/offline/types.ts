// The phone's event log, as data (docs/ANDROID_APP.md section 7 and Appendix B).
import type { JsonValue } from './canonical'

export type Json = { [key: string]: JsonValue }

/** Every event type the server accepts (backend/app/sync/events.py). */
export type EventType =
  | 'meeting.started' | 'meeting.opened_with_reason' | 'attendance.marked'
  | 'turn.started' | 'turn.recorded' | 'turn.confirmed' | 'turn.corrected'
  | 'group_transaction.added' | 'group_transaction.answered'
  | 'bank_transaction.recorded' | 'bank_transaction.answered'
  | 'loan_request.made' | 'loan_request.answered' | 'loan_request.decided' | 'loan.disbursement_requested'
  | 'withdrawal.requested' | 'proposal.consented'
  | 'cash.counted' | 'meeting.closed' | 'meeting.seal_requested'
  | 'signature.offline' | 'utterance.recorded'

/** What the phone signs. The hash covers every field but itself and the signature. */
export interface Envelope {
  id: string
  device_id: string
  seq: number
  prev_hash: string
  type: EventType
  group_id: string
  meeting_id: string | null
  at: string
  body: Json
  hash: string
  signature: string
}

/**
 * waiting   - not yet answered by the server (sent or not)
 * accepted  - applied once on the server
 * duplicate - the server had it already (a resend), with the first answer
 * refused   - the server said no; it shows under "needs attention"
 */
export type EventStatus = 'waiting' | 'accepted' | 'duplicate' | 'refused'

export interface StoredEvent extends Envelope {
  status: EventStatus
  result: Json | null
  error_code: string | null
  speak: string | null
  show: string | null
  sent_at: string | null
  answered_at: string | null
}

export interface OutboxState {
  device_id: string
  last_seq: number
  last_hash: string
  next_try_at: number          // ms since 1970: no flush before this
  backoff_ms: number
  blocked: string | null       // a refusal the server did not store: the chain stops until someone looks
}

export interface SyncState {
  cursor: number
  last_sync_at: string | null
  directory_version: string | null
  phrases_version: string | null
  snapshot_at: string | null
}

/** A refused event, for the office bearers to see with its reason. */
export interface Attention {
  event_id: string
  type: EventType
  meeting_id: string | null
  code: string
  speak: string | null
  show: string | null
  at: string
}

/** The phone's own key: it signs each event's hash under the "lekhasakhi:event:" prefix. */
export type { Signer } from '../native/deviceKey'

export const FIRST_PREV_HASH = '0'.repeat(64)
