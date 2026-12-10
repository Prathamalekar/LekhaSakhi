// The phone's database (section 6, openDatabase): SQLCipher on Android through the LocalDb plugin.
// One small interface, so offline/sqlStorage.ts runs the same on the phone and, in tests, on
// Node's own SQLite (testing/nodeDb.ts). Its key is made and kept in Java and never comes here.
import { LocalDbNative } from './plugins'

/** What SQLite keeps here: text, numbers and nulls (JSON goes in as text). */
export type SqlValue = string | number | null

export interface Statement {
  sql: string
  params?: SqlValue[]
}

export type Row = Record<string, SqlValue>

export interface Db {
  /** Every statement in one transaction: all of them, or none. */
  run(statements: Statement[]): Promise<void>
  /** The rows of one query. */
  all(sql: string, params?: SqlValue[]): Promise<Row[]>
}

/** lekhasakhi.db on the phone, opened on first use. */
export function phoneDatabase(): Db {
  return {
    run: (statements) => LocalDbNative.run({ statements }),
    all: async (sql, params = []) => (await LocalDbNative.all({ sql, params })).rows,
  }
}

/** A revoked phone: the database and its key are deleted. */
export function destroyPhoneDatabase(): Promise<void> {
  return LocalDbNative.destroy()
}
