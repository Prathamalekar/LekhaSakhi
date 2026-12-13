// A browser's own key, for someone who signs in from a laptop (a VO's office bearers, say): the
// same P-256 key as webDeviceKey.ts, its private half not extractable, but kept in this browser's
// IndexedDB so the browser stays bound between visits. The Android app uses the Keystore instead.
// The same database keeps the browser's binding (browserSessionStore); never localStorage.
import { b64url, concat, utf8 } from '../offline/canonical'
import { checkPrefix, type DeviceKey } from './deviceKey'
import type { SecureName, SecureStore } from './secureStore'

/** Where the key pair lives: IndexedDB in a browser, memory in tests. */
export interface KeyShelf {
  load(): Promise<CryptoKeyPair | null>
  save(pair: CryptoKeyPair): Promise<void>
  remove(): Promise<void>
}

const DB = 'lekhasakhi-device'
const STORE = 'keys'
const NAME = 'device'

function settled<T>(req: IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    req.onsuccess = () => resolve(req.result)
    req.onerror = () => reject(req.error ?? new Error('IndexedDB request failed'))
  })
}

function committed(tx: IDBTransaction): Promise<void> {
  return new Promise((resolve, reject) => {
    tx.oncomplete = () => resolve()
    tx.onerror = () => reject(tx.error ?? new Error('IndexedDB write failed'))
    tx.onabort = () => reject(tx.error ?? new Error('IndexedDB write aborted'))
  })
}

async function opened(): Promise<IDBDatabase> {
  const req = indexedDB.open(DB, 1)
  req.onupgradeneeded = () => { req.result.createObjectStore(STORE) }
  return settled(req)
}

async function write(change: (store: IDBObjectStore) => void): Promise<void> {
  const db = await opened()
  try {
    const tx = db.transaction(STORE, 'readwrite')
    change(tx.objectStore(STORE))
    await committed(tx)
  } finally {
    db.close()
  }
}

async function read(name: string): Promise<unknown> {
  const db = await opened()
  try {
    return await settled(db.transaction(STORE).objectStore(STORE).get(name))
  } finally {
    db.close()
  }
}

/** The browser's IndexedDB: a CryptoKey is kept as itself, so its private half never leaves. */
export const indexedDbShelf: KeyShelf = {
  load: async () => (await read(NAME) as CryptoKeyPair | undefined) ?? null,
  save: (pair) => write((store) => { store.put(pair, NAME) }),
  remove: () => write((store) => { store.delete(NAME) }),
}

/** The browser's binding, beside its key. store/device.ts keeps no tokens in it. */
export function browserSessionStore(): SecureStore {
  const named = (name: SecureName) => `secure:${name}`
  return {
    get: async (name) => {
      try {
        const value = await read(named(name))
        return typeof value === 'string' ? value : null
      } catch {
        return null                         // storage turned off: the browser is simply not bound
      }
    },
    set: (name, value) => write((store) => { store.put(value, named(name)) }),
    remove: (name) => write((store) => { store.delete(named(name)) }),
  }
}

/** In memory: tests. */
export function memoryShelf(): KeyShelf {
  let kept: CryptoKeyPair | null = null
  return {
    load: async () => kept,
    save: async (pair) => { kept = pair },
    remove: async () => { kept = null },
  }
}

/** The browser's key: made on first use, then the same one from the shelf on every visit. */
export function browserDeviceKey(shelf: KeyShelf = indexedDbShelf): DeviceKey {
  let pair: Promise<CryptoKeyPair> | null = null
  const current = () => (pair ??= (async () => {
    const kept = await shelf.load()
    if (kept) return kept
    const made = await crypto.subtle.generateKey({ name: 'ECDSA', namedCurve: 'P-256' }, false, ['sign', 'verify'])
    await shelf.save(made)
    return made
  })())
  return {
    ensure: async () => ({
      publicKey: b64url(new Uint8Array(await crypto.subtle.exportKey('spki', (await current()).publicKey))),
    }),
    sign: async (prefix, data) => {
      checkPrefix(prefix)
      return b64url(new Uint8Array(await crypto.subtle.sign(
        { name: 'ECDSA', hash: 'SHA-256' }, (await current()).privateKey, concat(utf8(prefix), data))))
    },
  }
}
