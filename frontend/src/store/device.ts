// The Android app's start (docs/ANDROID_APP.md section 5.3): the phone's own key and secure store
// go to store/session, and a bound group phone gets its encrypted event log (store/groupPhone),
// which then syncs while the app is open. app/ calls these; only store/ reaches native/.
import { ApiError } from '../api/errors'
import { androidDeviceKey } from '../native/androidDeviceKey'
import { browserDeviceKey, browserSessionStore, indexedDbShelf } from '../native/browserDeviceKey'
import type { DeviceKey } from '../native/deviceKey'
import { phoneDatabase, type Db } from '../native/db'
import { phoneSecureStore, type SecureStore } from '../native/secureStore'
import type { Phone } from '../offline/log'
import { flushOutbox } from '../offline/outbox'
import { pullChanges } from '../offline/pull'
import { sqlStorage } from '../offline/sqlStorage'
import { groupPhone, useGroupPhone as setGroupPhone } from './groupPhone'   // not a React hook: it hands the phone over
import * as session from './session'
import type { Me, Phrases } from './types'

/** Sent when the phone is bound; the server keeps it with the device. */
export const APP_VERSION = '0.1.0'

/** How often an open app sends what is waiting and reads what changed. */
export const SYNC_EVERY_MS = 30_000

let key: DeviceKey | null = null
let timer: ReturnType<typeof setInterval> | null = null

/** The session, kept as one encrypted value ("session": device id, tokens and the last "me"). */
export function keptIn(store: SecureStore): session.Keep {
  return {
    load: async () => {
      const raw = await store.get('session')
      return raw ? JSON.parse(raw) as session.Saved : null
    },
    save: async (saved) => {
      if (saved) await store.set('session', JSON.stringify(saved))
      else await store.remove('session')
    },
  }
}

/** Inside the Android app: sign in with the Keystore key, keep the session in the secure store. */
export function useThisPhone(deviceKey: DeviceKey = androidDeviceKey(), store: SecureStore = phoneSecureStore): void {
  key = deviceKey
  session.useDevice(deviceKey, keptIn(store))
}

const ULID = /^[0-9A-HJKMNP-TV-Z]{26}$/

/** What a browser keeps: only which device it is (an id, checked), never tokens or names. Each
 *  visit signs in afresh with its key and asks who it is, so a copy of its storage holds no session. */
export function onlyTheBinding(keep: session.Keep): session.Keep {
  return {
    load: async () => {
      const saved = await keep.load()
      return saved && ULID.test(saved.device_id) ? { device_id: saved.device_id, tokens: null } : null
    },
    save: (saved) => {
      if (saved && !ULID.test(saved.device_id)) return Promise.reject(new Error('not a device id'))
      return keep.save(saved ? { device_id: saved.device_id, tokens: null } : null)
    },
  }
}

/** In a browser: its own key and its binding in IndexedDB, once a code binds it. */
export function useThisBrowser(deviceKey: DeviceKey = browserDeviceKey(), store: SecureStore = browserSessionStore()): void {
  key = deviceKey
  session.useDevice(deviceKey, onlyTheBinding(keptIn(store)))
}

/** A code in a browser. If this browser's key already belongs to someone else (another person
 *  used this browser before), it makes a new key and tries once more: the code is still open. */
export async function enrolThisBrowser(code: string, appVersion: string = APP_VERSION): Promise<void> {
  try {
    await session.enrol(code, 'personal', appVersion)
  } catch (err) {
    if (!(err instanceof ApiError && err.code === 'device_known')) throw err
    await indexedDbShelf.remove()
    key = browserDeviceKey()
    session.useDevice(key, onlyTheBinding(keptIn(browserSessionStore())))
    await session.enrol(code, 'personal', appVersion)
  }
}

/** A browser that can no longer sign in forgets its binding and key; a new code binds it again. */
export async function forgetThisBrowser(store: SecureStore = browserSessionStore()): Promise<void> {
  await store.remove('session')
  await indexedDbShelf.remove()
}

const offline = (err: unknown) => err instanceof ApiError && err.status === 0

/** Send what waits, then read what changed. No network is not an error: it tries again later. */
export async function syncNow(phone: Phone): Promise<void> {
  try {
    await flushOutbox(phone)
    await pullChanges(phone)
  } catch (err) {
    if (!offline(err)) throw err
  }
}

/** A bound group phone: its log in the encrypted database, and syncing while the app is open. */
export async function startGroupPhone(me: Me, db: Db = phoneDatabase()): Promise<Phone | null> {
  if (!key || !me.device || !me.group_id) return null
  const phone: Phone = { storage: await sqlStorage(db), signer: key, deviceId: me.device.id, groupId: me.group_id }
  setGroupPhone(phone)
  const tick = () => { void syncNow(phone).catch(() => undefined) }   // a refusal is kept in the log's attention list
  tick()
  if (timer) clearInterval(timer)
  timer = setInterval(tick, SYNC_EVERY_MS)
  return phone
}

/** The spoken lines the group phone keeps (GET /phrases, saved with each snapshot). */
export async function keptPhrases(): Promise<Phrases | null> {
  return (await groupPhone()?.storage.cache<Phrases>('phrases')) ?? null
}

/** Stop syncing (tests, and sign-out). */
export function stopGroupPhone(): void {
  if (timer) clearInterval(timer)
  timer = null
  setGroupPhone(null)
}
