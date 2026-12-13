// flushOutbox (section 7.2): send waiting events in seq order, in batches, and keep each answer.
// Sending twice is safe: the server answers a resent event with "duplicate" and its first answer.
import { call } from '../api/client'
import { ApiError } from '../api/errors'
import { localTime } from './ids'
import { envelopeOf, type Phone } from './log'
import type { Answer, Retry } from './storage'
import type { Attention, Json, OutboxState, StoredEvent } from './types'

export const MAX_EVENTS = 50
export const MAX_BYTES = 256 * 1024
const FIRST_BACKOFF = 1000
const MAX_BACKOFF = 5 * 60 * 1000

/** Refusals the server does not store (steps 1 to 5): the phone's chain cannot go on past them. */
const NOT_STORED = new Set(['sync_wrong_device', 'device_revoked', 'sync_not_in_group', 'sync_bad_signature',
  'sync_bad_hash', 'sync_event_id_reused', 'sync_seq_gap', 'sync_prev_hash'])
const AFTER_REFUSED = 'sync_after_refused'

export interface FlushResult {
  sent: number
  accepted: number
  duplicate: number
  refused: number
  waiting: number
  /** Set when nothing could be sent: offline, backing off, or the chain is blocked. */
  stopped: 'offline' | 'backoff' | 'blocked' | null
}

interface ServerAnswer {
  id: string
  status: string
  first_status?: string | null
  result?: Json | null
  code?: string | null
  speak?: string | null
  show?: string | null
}

/** Batches of at most 50 events and 256 KB, in order. */
export function batches(events: StoredEvent[], maxEvents = MAX_EVENTS, maxBytes = MAX_BYTES): StoredEvent[][] {
  const out: StoredEvent[][] = []
  let current: StoredEvent[] = []
  let size = 0
  for (const e of events) {
    const bytes = new TextEncoder().encode(JSON.stringify(envelopeOf(e))).length
    if (current.length && (current.length >= maxEvents || size + bytes > maxBytes)) {
      out.push(current)
      current = []
      size = 0
    }
    current.push(e)
    size += bytes
  }
  if (current.length) out.push(current)
  return out
}

/** 1 s, 2 s, 4 s ... up to 5 minutes, with up to a fifth more at random so phones do not crowd. */
export function nextBackoff(previous: number, random = Math.random()): { backoff: number; wait: number } {
  const backoff = previous ? Math.min(previous * 2, MAX_BACKOFF) : FIRST_BACKOFF
  return { backoff, wait: Math.round(backoff * (1 + random / 5)) }
}

function answerOf(a: ServerAnswer, at: string): Answer {
  const refused = a.status === 'refused' || (a.status === 'duplicate' && a.first_status === 'refused')
  return {
    status: refused ? 'refused' : a.status === 'duplicate' ? 'duplicate' : 'accepted',
    result: a.result ?? null, error_code: a.code ?? null, speak: a.speak ?? null, show: a.show ?? null, answered_at: at,
  }
}

/** Send what is waiting. Call it after every append when online, and again on a timer. */
async function retryOf(phone: Phone): Promise<Retry> {
  const { next_try_at, backoff_ms, blocked } = (await phone.storage.outbox())!
  return { next_try_at, backoff_ms, blocked }
}

export async function flushOutbox(phone: Phone, now = Date.now()): Promise<FlushResult> {
  const result: FlushResult = { sent: 0, accepted: 0, duplicate: 0, refused: 0, waiting: 0, stopped: null }
  const outbox: OutboxState | null = await phone.storage.outbox()
  const done = async () => ({ ...result, waiting: (await phone.storage.waiting(Number.MAX_SAFE_INTEGER)).length })
  if (!outbox) return done()
  if (outbox.blocked) return { ...(await done()), stopped: 'blocked' }
  if (now < outbox.next_try_at) return { ...(await done()), stopped: 'backoff' }

  for (let round = 0; round < 1000; round++) {
    const waiting = await phone.storage.waiting(MAX_EVENTS)
    if (!waiting.length) break
    const batch = batches(waiting)[0]
    const at = localTime()
    await phone.storage.markSent(batch.map((e) => e.id), at)
    let answers: ServerAnswer[]
    try {
      const out = await call('post', '/sync/events', { body: { device_id: phone.deviceId, events: batch.map(envelopeOf) } })
      answers = out.results as ServerAnswer[]
    } catch (err) {
      const status = err instanceof ApiError ? err.status : 0
      if (status === 0 || status >= 500) {
        const { backoff, wait } = nextBackoff(outbox.backoff_ms)
        await phone.storage.setRetry({ blocked: outbox.blocked, backoff_ms: backoff, next_try_at: now + wait })
        return { ...(await done()), stopped: 'offline' }
      }
      const code = err instanceof ApiError ? err.code : 'sync_failed'
      await phone.storage.setRetry({ ...(await retryOf(phone)), blocked: code })
      return { ...(await done()), stopped: 'blocked' }
    }
    result.sent += batch.length
    let stop = false
    for (const a of answers) {
      if (a.status === 'refused' && a.code === AFTER_REFUSED) continue       // sent again next round
      const event = batch.find((e) => e.id === a.id)
      if (!event) continue
      const answer = answerOf(a, at)
      let item: Attention | undefined
      if (answer.status === 'refused') {
        result.refused++
        item = { event_id: event.id, type: event.type, meeting_id: event.meeting_id, code: answer.error_code ?? 'refused',
          speak: answer.speak, show: answer.show, at }
      } else if (answer.status === 'duplicate') {
        result.duplicate++
      } else {
        result.accepted++
      }
      await phone.storage.answer(event.id, answer, item)
      if (answer.status === 'refused' && NOT_STORED.has(answer.error_code ?? '')) {
        await phone.storage.setRetry({ ...(await retryOf(phone)), blocked: answer.error_code })
        stop = true
      }
    }
    if (stop) return { ...(await done()), stopped: 'blocked' }
  }
  await phone.storage.setRetry({ ...(await retryOf(phone)), backoff_ms: 0, next_try_at: 0 })
  return done()
}
