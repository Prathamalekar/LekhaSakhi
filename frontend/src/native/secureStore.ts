// The secure store (section 6): small strings encrypted with an AES-256-GCM key in the Android
// Keystore and kept in app-private storage. Never localStorage, never the SQLite file.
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

/** In memory: the browser and tests. */
export function memorySecureStore(): SecureStore {
  const kept = new Map<SecureName, string>()
  return {
    get: async (name) => kept.get(name) ?? null,
    set: async (name, value) => { kept.set(name, value) },
    remove: async (name) => { kept.delete(name) },
  }
}
