/// <reference types="node" />
// The phone's database interface (native/db.ts) over Node's own SQLite, so the SQL storage runs in
// Vitest exactly as it runs over SQLCipher on the phone. Tests only.
import { DatabaseSync } from 'node:sqlite'
import type { Db, Row, SqlValue } from '../native/db'

export function nodeDb(path = ':memory:'): Db & { close(): void } {
  const db = new DatabaseSync(path)
  return {
    run: async (statements) => {
      db.exec('BEGIN')
      try {
        for (const s of statements) db.prepare(s.sql).run(...(s.params ?? []))
        db.exec('COMMIT')
      } catch (err) {
        db.exec('ROLLBACK')
        throw err
      }
    },
    all: async (sql, params: SqlValue[] = []) => db.prepare(sql).all(...params) as Row[],
    close: () => db.close(),
  }
}
