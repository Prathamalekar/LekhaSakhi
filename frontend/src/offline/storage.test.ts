// OfflineStorage gives the same answers in memory and over the phone's SQL tables (Node's SQLite
// here, SQLCipher on the phone), and the tables keep the log's rules themselves.
import { describe, expect, it } from 'vitest'
import { nodeDb } from '../testing/nodeDb'
import { MIGRATIONS, migrate } from './schema'
import { sqlStorage } from './sqlStorage'
import { memoryStorage, type OfflineStorage } from './storage'
import type { Attention, OutboxState, StoredEvent } from './types'

const event = (seq: number, meetingId: string | null = 'M1'): StoredEvent => ({
  id: `E${seq}`, device_id: 'D', seq, prev_hash: `h${seq - 1}`, type: 'turn.recorded', group_id: 'G', meeting_id: meetingId,
  at: '2026-12-11T10:00:00+05:30', body: { turn_id: 'T', savings: 100, words: 'सौ रुपये', nested: { a: [1, null] } },
  hash: `h${seq}`, signature: 'sig', status: 'waiting', result: null, error_code: null, speak: null, show: null,
  sent_at: null, answered_at: null,
})

const outbox = (seq: number): OutboxState =>
  ({ device_id: 'D', last_seq: seq, last_hash: `h${seq}`, next_try_at: 1_765_000_000_000, backoff_ms: 2000, blocked: null })

const STORAGES: [string, () => Promise<OfflineStorage>][] = [
  ['in memory', async () => memoryStorage()],
  ['in SQLite', () => sqlStorage(nodeDb())],
]

describe.each(STORAGES)('OfflineStorage %s', (_, make) => {
  it('starts empty', async () => {
    const s = await make()
    expect(await s.outbox()).toBeNull()
    expect(await s.events()).toEqual([])
    expect(await s.attention()).toEqual([])
    expect(await s.sync()).toEqual({ cursor: 0, last_sync_at: null, directory_version: null, phrases_version: null, snapshot_at: null })
    expect(await s.cache('snapshot')).toBeNull()
  })

  it('appends events with the outbox, in seq order, and finds a meeting\'s', async () => {
    const s = await make()
    await s.append(event(1), outbox(1))
    await s.append(event(2, null), outbox(2))
    await s.append(event(3), outbox(3))
    expect(await s.outbox()).toEqual(outbox(3))
    expect(await s.events()).toEqual([event(1), event(2, null), event(3)])
    expect((await s.events('M1')).map((e) => e.seq)).toEqual([1, 3])
    expect((await s.waiting(2)).map((e) => e.id)).toEqual(['E1', 'E2'])
    await expect(s.append(event(1), outbox(1))).rejects.toThrow()
    expect(await s.outbox()).toEqual(outbox(3))             // the failed append changed nothing
  })

  it('answers an event once; a refusal goes to attention in the same step', async () => {
    const s = await make()
    await s.append(event(1), outbox(1))
    await s.append(event(2), outbox(2))
    await s.markSent(['E1', 'E2'], '2026-12-11T10:01:00+05:30')
    await s.answer('E1', { status: 'accepted', result: { read_back: 'सौ', n: 3 }, error_code: null, speak: null, show: null, answered_at: 't1' })
    const item: Attention = { event_id: 'E2', type: 'turn.recorded', meeting_id: 'M1', code: 'turn_closed', speak: 'बंद', show: 'closed', at: 't2' }
    await s.answer('E2', { status: 'refused', result: null, error_code: 'turn_closed', speak: 'बंद', show: 'closed', answered_at: 't2' }, item)
    await s.answer('E1', { status: 'refused', result: null, error_code: 'x', speak: null, show: null, answered_at: 't3' }, { ...item, event_id: 'E1' })
    const [e1, e2] = await s.events()
    expect(e1).toMatchObject({ status: 'accepted', result: { read_back: 'सौ', n: 3 }, sent_at: '2026-12-11T10:01:00+05:30', answered_at: 't1' })
    expect(e2).toMatchObject({ status: 'refused', error_code: 'turn_closed', speak: 'बंद' })
    expect(await s.attention()).toEqual([item])
    expect(await s.waiting(10)).toEqual([])
    await expect(s.answer('E9', { status: 'accepted', result: null, error_code: null, speak: null, show: null, answered_at: 't' })).rejects.toThrow()
  })

  it('keeps the sync state, the outbox and named caches', async () => {
    const s = await make()
    await s.setSync({ cursor: 42, last_sync_at: 't', directory_version: 'd1', phrases_version: 'p1', snapshot_at: 's' })
    expect(await s.sync()).toEqual({ cursor: 42, last_sync_at: 't', directory_version: 'd1', phrases_version: 'p1', snapshot_at: 's' })
    await s.append(event(1), outbox(1))
    await s.setRetry({ next_try_at: 9, backoff_ms: 5, blocked: 'bad_signature' })
    expect(await s.outbox()).toEqual({ ...outbox(1), next_try_at: 9, backoff_ms: 5, blocked: 'bad_signature' })
    expect((await s.lastEvent())?.seq).toBe(1)
    await s.setCache('snapshot', { members: [{ id: 'A', name: 'सुनीता' }], cursor: 7 })
    await s.setCache('snapshot', { members: [], cursor: 8 })
    expect(await s.cache('snapshot')).toEqual({ members: [], cursor: 8 })
  })

  it('hands out copies: changing what came back changes nothing kept', async () => {
    const s = await make()
    await s.append(event(1), outbox(1))
    const [e] = await s.events();
    (e.body as { savings: number }).savings = 999
    expect((await s.events())[0].body.savings).toBe(100)
  })
})

describe('the phone\'s tables', () => {
  it('migrate runs each migration once', async () => {
    const db = nodeDb()
    expect(await migrate(db)).toBe(MIGRATIONS.length)
    expect(await migrate(db)).toBe(MIGRATIONS.length)
    expect(await db.all('SELECT version FROM schema_version')).toEqual([{ version: 1 }])
  })

  it('an event\'s signed fields never change, it is answered once, and it is never deleted', async () => {
    const db = nodeDb()
    const s = await sqlStorage(db)
    await s.append(event(1), outbox(1))
    await expect(db.run([{ sql: "UPDATE event SET body = '{}' WHERE id = 'E1'" }])).rejects.toThrow(/append-only/)
    await expect(db.run([{ sql: "DELETE FROM event WHERE id = 'E1'" }])).rejects.toThrow(/append-only/)
    await db.run([{ sql: "UPDATE event SET status = 'accepted' WHERE id = 'E1'" }])
    await expect(db.run([{ sql: "UPDATE event SET status = 'refused' WHERE id = 'E1'" }])).rejects.toThrow(/answered once/)
    await db.run([{ sql: "UPDATE event SET sent_at = 'again' WHERE id = 'E1'" }])   // a resend may be noted
  })

  it('reopening the same file finds what was kept', async () => {
    const { mkdtempSync, rmSync } = await import('node:fs')
    const { join } = await import('node:path')
    const { tmpdir } = await import('node:os')
    const dir = mkdtempSync(join(tmpdir(), 'lekhasakhi-'))
    try {
      const first = nodeDb(join(dir, 'lekhasakhi.db'))
      await (await sqlStorage(first)).append(event(1), outbox(1))
      first.close()
      const again = nodeDb(join(dir, 'lekhasakhi.db'))
      expect((await (await sqlStorage(again)).events()).map((e) => e.id)).toEqual(['E1'])
      again.close()
    } finally {
      rmSync(dir, { recursive: true, force: true })
    }
  })
})
