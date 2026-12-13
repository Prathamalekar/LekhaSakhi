// OfflineStorage (storage.ts) over the phone's database (schema.ts): the same answers as the
// in-memory version, checked by storage.test.ts against both.
import type { Db, Row, SqlValue } from '../native/db'
import { migrate } from './schema'
import { FRESH_SYNC, type OfflineStorage } from './storage'
import type { Attention, EventStatus, EventType, Json, OutboxState, StoredEvent, SyncState } from './types'

const EVENT_COLUMNS = [
  'id', 'device_id', 'seq', 'prev_hash', 'type', 'group_id', 'meeting_id', 'at', 'body', 'hash', 'signature',
  'status', 'result', 'error_code', 'speak', 'show', 'sent_at', 'answered_at',
] as const

const text = (v: SqlValue): string | null => (v === null ? null : String(v))
const json = (v: SqlValue): Json | null => (v === null ? null : JSON.parse(String(v)) as Json)

function eventOf(r: Row): StoredEvent {
  return {
    id: String(r.id), device_id: String(r.device_id), seq: Number(r.seq), prev_hash: String(r.prev_hash),
    type: String(r.type) as EventType, group_id: String(r.group_id), meeting_id: text(r.meeting_id), at: String(r.at),
    body: json(r.body) ?? {}, hash: String(r.hash), signature: String(r.signature),
    status: String(r.status) as EventStatus, result: json(r.result), error_code: text(r.error_code),
    speak: text(r.speak), show: text(r.show), sent_at: text(r.sent_at), answered_at: text(r.answered_at),
  }
}

function eventRow(e: StoredEvent): SqlValue[] {
  return [
    e.id, e.device_id, e.seq, e.prev_hash, e.type, e.group_id, e.meeting_id, e.at, JSON.stringify(e.body), e.hash,
    e.signature, e.status, e.result === null ? null : JSON.stringify(e.result), e.error_code, e.speak, e.show,
    e.sent_at, e.answered_at,
  ]
}

const outboxSql = {
  sql: `INSERT INTO outbox_state (one, device_id, last_seq, last_hash, next_try_at, backoff_ms, blocked)
        VALUES (1, ?, ?, ?, ?, ?, ?)
        ON CONFLICT (one) DO UPDATE SET device_id = excluded.device_id, last_seq = excluded.last_seq,
          last_hash = excluded.last_hash, next_try_at = excluded.next_try_at, backoff_ms = excluded.backoff_ms,
          blocked = excluded.blocked`,
}
const outboxParams = (o: OutboxState): SqlValue[] =>
  [o.device_id, o.last_seq, o.last_hash, o.next_try_at, o.backoff_ms, o.blocked]

/** Open the storage on a database, bringing its tables up to date first. */
export async function sqlStorage(db: Db): Promise<OfflineStorage> {
  await migrate(db)
  const placeholders = EVENT_COLUMNS.map(() => '?').join(', ')

  return {
    outbox: async () => {
      const [r] = await db.all('SELECT * FROM outbox_state WHERE one = 1')
      if (!r) return null
      return {
        device_id: String(r.device_id), last_seq: Number(r.last_seq), last_hash: String(r.last_hash),
        next_try_at: Number(r.next_try_at), backoff_ms: Number(r.backoff_ms), blocked: text(r.blocked),
      }
    },
    append: async (event, outbox) => {
      await db.run([
        { sql: `INSERT INTO event (${EVENT_COLUMNS.join(', ')}) VALUES (${placeholders})`, params: eventRow(event) },
        { ...outboxSql, params: outboxParams(outbox) },
      ])
    },
    setRetry: async (r) => {
      await db.run([{ sql: 'UPDATE outbox_state SET next_try_at = ?, backoff_ms = ?, blocked = ? WHERE one = 1',
        params: [r.next_try_at, r.backoff_ms, r.blocked] }])
    },
    lastEvent: async () => {
      const [r] = await db.all('SELECT * FROM event ORDER BY seq DESC LIMIT 1')
      return r ? eventOf(r) : null
    },
    waiting: async (limit) =>
      (await db.all("SELECT * FROM event WHERE status = 'waiting' ORDER BY seq LIMIT ?", [limit])).map(eventOf),
    markSent: async (ids, at) => {
      if (ids.length === 0) return
      await db.run([{ sql: `UPDATE event SET sent_at = ? WHERE id IN (${ids.map(() => '?').join(', ')})`, params: [at, ...ids] }])
    },
    answer: async (id, a, item) => {
      const [r] = await db.all('SELECT status FROM event WHERE id = ?', [id])
      if (!r) throw new Error(`no event ${id}`)
      if (r.status !== 'waiting') return                        // answered once only
      await db.run([
        ...(item ? [{
          sql: `INSERT OR IGNORE INTO attention (event_id, type, meeting_id, code, speak, show, at) VALUES (?, ?, ?, ?, ?, ?, ?)`,
          params: [item.event_id, item.type, item.meeting_id, item.code, item.speak, item.show, item.at],
        }] : []),
        {
          sql: `UPDATE event SET status = ?, result = ?, error_code = ?, speak = ?, show = ?, answered_at = ?
                WHERE id = ? AND status = 'waiting'`,
          params: [a.status, a.result === null ? null : JSON.stringify(a.result), a.error_code, a.speak, a.show, a.answered_at, id],
        },
      ])
    },
    events: async (meetingId) => (meetingId === undefined
      ? await db.all('SELECT * FROM event ORDER BY seq')
      : await db.all('SELECT * FROM event WHERE meeting_id = ? ORDER BY seq', [meetingId])).map(eventOf),
    attention: async () => (await db.all('SELECT * FROM attention ORDER BY rowid')).map((r): Attention => ({
      event_id: String(r.event_id), type: String(r.type) as EventType, meeting_id: text(r.meeting_id),
      code: String(r.code), speak: text(r.speak), show: text(r.show), at: String(r.at),
    })),
    dismiss: async (eventId) => { await db.run([{ sql: 'DELETE FROM attention WHERE event_id = ?', params: [eventId] }]) },
    sync: async () => {
      const [r] = await db.all('SELECT * FROM sync_state WHERE one = 1')
      if (!r) return { ...FRESH_SYNC }
      return {
        cursor: Number(r.cursor), last_sync_at: text(r.last_sync_at), directory_version: text(r.directory_version),
        phrases_version: text(r.phrases_version), snapshot_at: text(r.snapshot_at),
      } satisfies SyncState
    },
    setSync: async (s) => {
      await db.run([{
        sql: `INSERT INTO sync_state (one, cursor, last_sync_at, directory_version, phrases_version, snapshot_at)
              VALUES (1, ?, ?, ?, ?, ?)
              ON CONFLICT (one) DO UPDATE SET cursor = excluded.cursor, last_sync_at = excluded.last_sync_at,
                directory_version = excluded.directory_version, phrases_version = excluded.phrases_version,
                snapshot_at = excluded.snapshot_at`,
        params: [s.cursor, s.last_sync_at, s.directory_version, s.phrases_version, s.snapshot_at],
      }])
    },
    cache: async <T>(name: string) => {
      const [r] = await db.all('SELECT value FROM cache WHERE name = ?', [name])
      return r ? JSON.parse(String(r.value)) as T : null
    },
    setCache: async (name, value) => {
      await db.run([{
        sql: 'INSERT INTO cache (name, value) VALUES (?, ?) ON CONFLICT (name) DO UPDATE SET value = excluded.value',
        params: [name, JSON.stringify(value)],
      }])
    },
  }
}
