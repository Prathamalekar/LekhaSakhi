// The secure store (section 6): small strings encrypted with an AES-256-GCM key in the Android
// Keystore and kept in app-private storage. On the phone never localStorage, never the SQLite file.
import { SecureStoreNative, type SecureName } from './plugins'

export type { SecureName } from './plugins'

export interface SecureStore {
  get(name: SecureName): Promise<string | null>
  set(name: SecureName, value: string): Promise<void>
  remove(name: SecureName): Promise<void>
}

export const phoneSecureStore: SecureStore = {
  get: async (key) => (await SecureStoreNative.get({ key })).value ?? null,
  set: (key, value) => SecureStoreNative.set({ key, value }),
  remove: (key) => SecureStoreNative.remove({ key }),
}

/**
 * A browser bound with a code (a laptop has no Keystore): the session in this browser's own
 * storage. Its tokens are short-lived, and a new one needs a signature from the browser's key,
 * whose private half cannot be read out (native/browserDeviceKey.ts).
 */
export function browserSecureStore(storage: Pick<Storage, 'getItem' | 'setItem' | 'removeItem'> = localStorage): SecureStore {
  const named = (name: SecureName) => `lekhasakhi.${name}`
  return {
    get: async (name) => {
      try {
        return storage.getItem(named(name))
      } catch {
        return null                         // storage turned off: the browser is simply not bound
      }
    },
    set: async (name, value) => { storage.setItem(named(name), value) },
    remove: async (name) => { storage.removeItem(named(name)) },
  }
}

/** In memory: tests. */
export function memorySecureStore(): SecureStore {
  const kept = new Map<SecureName, string>()
  return {
    get: async (name) => kept.get(name) ?? null,
    set: async (name, value) => { kept.set(name, value) },
    remove: async (name) => { kept.delete(name) },
  }
}
