// The phone's database tables (section 7.1), as numbered migrations. Each runs once, in order,
// in one transaction with its version row; opening an up-to-date database changes nothing.
//
// The event log keeps the server's rules on the phone too: an event's signed fields never change
// and no event is deleted (triggers), and its answer (status, result) is written once.
// The caches are named JSON entries in one table (snapshot, directory, phrases, position:<id>):
// the change feed names what changed, and the phone reads the whole of it again.
import type { Db } from '../native/db'

export const MIGRATIONS: string[][] = [
  [
    `CREATE TABLE event (
      id TEXT PRIMARY KEY,
      device_id TEXT NOT NULL,
      seq INTEGER NOT NULL UNIQUE,
      prev_hash TEXT NOT NULL,
      type TEXT NOT NULL,
      group_id TEXT NOT NULL,
      meeting_id TEXT,
      at TEXT NOT NULL,
      body TEXT NOT NULL,
      hash TEXT NOT NULL,
      signature TEXT NOT NULL,
      status TEXT NOT NULL CHECK (status IN ('waiting', 'accepted', 'duplicate', 'refused')),
      result TEXT,
      error_code TEXT,
      speak TEXT,
      show TEXT,
      sent_at TEXT,
      answered_at TEXT
    )`,
    'CREATE INDEX event_status_seq ON event (status, seq)',
    'CREATE INDEX event_meeting_seq ON event (meeting_id, seq)',
    `CREATE TRIGGER event_signed_fields_fixed
      BEFORE UPDATE OF id, device_id, seq, prev_hash, type, group_id, meeting_id, at, body, hash, signature ON event
      BEGIN SELECT RAISE(ABORT, 'events are append-only'); END`,
    `CREATE TRIGGER event_answered_once
      BEFORE UPDATE OF status, result, error_code, speak, show, answered_at ON event
      WHEN OLD.status <> 'waiting'
      BEGIN SELECT RAISE(ABORT, 'an event is answered once'); END`,
    `CREATE TRIGGER event_never_deleted
      BEFORE DELETE ON event
      BEGIN SELECT RAISE(ABORT, 'events are append-only'); END`,
    `CREATE TABLE outbox_state (
      one INTEGER PRIMARY KEY CHECK (one = 1),
      device_id TEXT NOT NULL,
      last_seq INTEGER NOT NULL,
      last_hash TEXT NOT NULL,
      next_try_at INTEGER NOT NULL,
      backoff_ms INTEGER NOT NULL,
      blocked TEXT
    )`,
    `CREATE TABLE sync_state (
      one INTEGER PRIMARY KEY CHECK (one = 1),
      cursor INTEGER NOT NULL,
      last_sync_at TEXT,
      directory_version TEXT,
      phrases_version TEXT,
      snapshot_at TEXT
    )`,
    `CREATE TABLE attention (
      event_id TEXT PRIMARY KEY,
      type TEXT NOT NULL,
      meeting_id TEXT,
      code TEXT NOT NULL,
      speak TEXT,
      show TEXT,
      at TEXT NOT NULL
    )`,
    'CREATE TABLE cache (name TEXT PRIMARY KEY, value TEXT NOT NULL)',
  ],
]

/** Bring the database up to the newest version. Returns the version it is at. */
export async function migrate(db: Db): Promise<number> {
  await db.run([{ sql: 'CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL)' }])
  const rows = await db.all('SELECT max(version) AS v FROM schema_version')
  let version = Number(rows[0]?.v ?? 0)
  for (; version < MIGRATIONS.length; version++) {
    await db.run([
      ...MIGRATIONS[version].map((sql) => ({ sql })),
      { sql: 'INSERT INTO schema_version (version) VALUES (?)', params: [version + 1] },
    ])
  }
  return version
}
