// Where the event log and the caches are kept. One interface, two places: in memory (Vitest, and
// the browser, which keeps nothing) and the phone's encrypted SQLite database (sqlStorage.ts).
// Events are append-only: once written, only status, result and the answer times change, once.
import type { Attention, OutboxState, StoredEvent, SyncState } from './types'

export type Answer = Pick<StoredEvent, 'status' | 'result' | 'error_code' | 'speak' | 'show' | 'answered_at'>
export type Retry = Pick<OutboxState, 'next_try_at' | 'backoff_ms' | 'blocked'>

export interface OfflineStorage {
  outbox(): Promise<OutboxState | null>
  /** Write the event and move the outbox on, in one transaction. */
  append(event: StoredEvent, outbox: OutboxState): Promise<void>
  /** The retry fields only: seq and hash move with `append` alone, so a flush never winds them back. */
  setRetry(retry: Retry): Promise<void>
  /** The newest event by seq: the chain's head, whatever the outbox row says. */
  lastEvent(): Promise<StoredEvent | null>
  /** Events still waiting for an answer, in seq order. */
  waiting(limit: number): Promise<StoredEvent[]>
  markSent(ids: string[], at: string): Promise<void>
  /** The server's answer to one event. A refused one is added to attention in the same step. */
  answer(id: string, answer: Answer, attention?: Attention): Promise<void>
  /** Every event, in seq order; with a meeting, only that meeting's. */
  events(meetingId?: string): Promise<StoredEvent[]>
  attention(): Promise<Attention[]>
  /** An office bearer has read this notice: it leaves the list. The refused event stays in the log. */
  dismiss(eventId: string): Promise<void>
  sync(): Promise<SyncState>
  setSync(state: SyncState): Promise<void>
  /** Named copies of what the server sent (snapshot, directory, phrases, positions). */
  cache<T>(name: string): Promise<T | null>
  setCache<T>(name: string, value: T): Promise<void>
}

export const FRESH_SYNC: SyncState = { cursor: 0, last_sync_at: null, directory_version: null, phrases_version: null, snapshot_at: null }

const copy = <T>(value: T): T => structuredClone(value)

/** Everything in memory: tests, and the browser (which has no device and so no log). */
export function memoryStorage(): OfflineStorage {
  let outbox: OutboxState | null = null
  const events: StoredEvent[] = []
  const attention: Attention[] = []
  let sync: SyncState = { ...FRESH_SYNC }
  const caches = new Map<string, unknown>()

  return {
    outbox: async () => (outbox ? copy(outbox) : null),
    append: async (event, next) => {
      if (events.some((e) => e.id === event.id)) throw new Error(`event ${event.id} exists`)
      events.push(copy(event))
      outbox = copy(next)
    },
    setRetry: async ({ next_try_at, backoff_ms, blocked }) => {
      if (outbox) outbox = { ...outbox, next_try_at, backoff_ms, blocked }
    },
    lastEvent: async () => {
      const last = events.reduce<StoredEvent | null>((top, e) => (top && top.seq > e.seq ? top : e), null)
      return last ? copy(last) : null
    },
    waiting: async (limit) => events.filter((e) => e.status === 'waiting').slice(0, limit).map(copy),
    markSent: async (ids, at) => {
      for (const e of events) if (ids.includes(e.id)) e.sent_at = at
    },
    answer: async (id, answer, item) => {
      const e = events.find((x) => x.id === id)
      if (!e) throw new Error(`no event ${id}`)
      if (e.status !== 'waiting') return                   // answered once only
      Object.assign(e, answer)
      if (item) attention.push(copy(item))
    },
    events: async (meetingId) => events.filter((e) => meetingId === undefined || e.meeting_id === meetingId).map(copy),
    attention: async () => attention.map(copy),
    dismiss: async (eventId) => {
      const at = attention.findIndex((a) => a.event_id === eventId)
      if (at >= 0) attention.splice(at, 1)
    },
    sync: async () => copy(sync),
    setSync: async (next) => { sync = copy(next) },
    cache: async <T>(name: string) => (caches.has(name) ? copy(caches.get(name)) as T : null),
    setCache: async (name, value) => { caches.set(name, copy(value)) },
  }
}
