// appendEvent and meetingLock (section 7.2): the phone's signed, hash-chained log.
// Every meeting write on the group phone is an event first; the outbox sends it (outbox.ts).
import { canonicalJson, fromHex, isWholeRupees, sha256Hex } from './canonical'
import { localTime, newId } from './ids'
import type { OfflineStorage } from './storage'
import { FIRST_PREV_HASH, type Envelope, type EventType, type Json, type Signer, type StoredEvent } from './types'

/** This phone, as the log needs it. */
export interface Phone {
  storage: OfflineStorage
  signer: Signer
  deviceId: string
  groupId: string
}

export const EVENT_PREFIX = 'lekhasakhi:event:'

/** Fields that carry rupees in any event body: each must be a whole, non-negative number. */
const MONEY = ['savings', 'repayment', 'fine', 'amount', 'interest', 'counted'] as const

export class OfflineError extends Error {
  code: string
  constructor(code: string, message: string) {
    super(message)
    this.code = code
  }
}

/** The hash of an envelope: sha256 of the canonical JSON of every signed field. */
export async function envelopeHash(env: Omit<Envelope, 'hash' | 'signature'>): Promise<string> {
  const { id, device_id, seq, prev_hash, type, group_id, meeting_id, at, body } = env
  return sha256Hex(canonicalJson({ id, device_id, seq, prev_hash, type, group_id, meeting_id, at, body }))
}

function checkMoney(body: Json): void {
  for (const field of MONEY) {
    if (field in body && !isWholeRupees(body[field])) {
      throw new OfflineError('not_whole_rupees', `${field} must be whole rupees`)
    }
  }
}

/** Is this phone the meeting's writer? Set by this phone's own meeting.started, or the snapshot. */
export async function meetingLock(phone: Phone, meetingId: string): Promise<'mine' | 'other' | 'none'> {
  const mine = (await phone.storage.events(meetingId)).some((e) => e.type === 'meeting.started' && e.status !== 'refused')
  if (mine) return 'mine'
  const snap = await phone.storage.cache<{ meeting: { id: string; device_id: string | null } | null }>('snapshot')
  const m = snap?.meeting
  if (m?.id === meetingId && m.device_id) return m.device_id === phone.deviceId ? 'mine' : 'other'
  return 'none'
}

let chain: Promise<unknown> = Promise.resolve()

/** One append at a time, so seq and prev_hash never race. */
function serial<T>(work: () => Promise<T>): Promise<T> {
  const run = chain.then(work, work)
  chain = run.catch(() => undefined)
  return run
}

/**
 * Build the envelope, hash and sign it, and write it with the outbox's new position in one step.
 * Refused while another phone holds the meeting (her own "haan" to a proposal is the exception).
 */
export function appendEvent(phone: Phone, type: EventType, body: Json, opts: { meetingId?: string | null; id?: string } = {}): Promise<StoredEvent> {
  return serial(async () => {
    checkMoney(body)
    const meetingId = opts.meetingId ?? null
    if (meetingId && type !== 'proposal.consented' && type !== 'meeting.started'
        && await meetingLock(phone, meetingId) === 'other') {
      throw new OfflineError('meeting_locked', 'Yeh baithak doosre phone par chal rahi hai.')
    }
    const outbox = await phone.storage.outbox()
      ?? { device_id: phone.deviceId, last_seq: 0, last_hash: FIRST_PREV_HASH, next_try_at: 0, backoff_ms: 0, blocked: null }
    // The stored events are the chain: if the outbox row fell behind them, they win.
    const last = await phone.storage.lastEvent()
    const head = last && last.seq > outbox.last_seq ? { seq: last.seq, hash: last.hash } : { seq: outbox.last_seq, hash: outbox.last_hash }
    const unsigned = {
      id: opts.id ?? newId(), device_id: phone.deviceId, seq: head.seq + 1, prev_hash: head.hash,
      type, group_id: phone.groupId, meeting_id: meetingId, at: localTime(), body,
    }
    const hash = await envelopeHash(unsigned)
    const signature = await phone.signer.sign(EVENT_PREFIX, fromHex(hash))
    const event: StoredEvent = {
      ...unsigned, hash, signature, status: 'waiting', result: null, error_code: null, speak: null, show: null,
      sent_at: null, answered_at: null,
    }
    await phone.storage.append(event, { ...outbox, last_seq: event.seq, last_hash: hash })
    return event
  })
}

/** What the server needs of a stored event: the envelope only. */
export function envelopeOf(e: StoredEvent): Envelope {
  const { id, device_id, seq, prev_hash, type, group_id, meeting_id, at, body, hash, signature } = e
  return { id, device_id, seq, prev_hash, type, group_id, meeting_id, at, body, hash, signature }
}
