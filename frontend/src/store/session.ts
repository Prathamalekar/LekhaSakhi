// Section 8.1: who this phone is, and what the app needs before its first screen.
//
// A phone signs in with its device key (S4): the server sends a challenge, the key signs it, and
// the server answers with tokens. The key and the token store come from the native layer
// (store/device.ts); in the browser there are none, and on localhost DEV_SIGN_IN answers instead.
import { call, setAuth } from '../api/client'
import { ApiError } from '../api/errors'
import { fromB64url } from '../offline/canonical'
import type { DeviceKey } from '../native/deviceKey'
import type { ConsentNotice, Config, Device, Me, Phrases, Tokens } from '../api/types'

/** The phone's own P-256 key in the Android Keystore (native/). It never leaves the phone. */
export type { DeviceKey } from '../native/deviceKey'

/** Where the tokens and the device id are kept between starts (on the phone: store/device.ts). */
export interface Keep {
  load(): Promise<Saved | null>
  save(saved: Saved | null): Promise<void>
}

export interface Saved {
  device_id: string
  tokens: Tokens | null
  /** Who signed in last (GET /me), so the app knows its mode with no network. */
  me?: Me | null
}

/** In memory only: the browser, and tests. */
export function memoryKeep(): Keep {
  let saved: Saved | null = null
  return {
    load: async () => saved,
    save: async (next) => { saved = next },
  }
}

let key: DeviceKey | null = null
let keep: Keep = memoryKeep()
let current: Saved | null = null
let cachedMe: Me | null = null

/** The phone hands its key and store over once, at start (store/device.ts). */
export function useDevice(deviceKey: DeviceKey | null, store: Keep): void {
  key = deviceKey
  keep = store
  current = null
  cachedMe = null
  setAuth(null)
}

function live(tokens: Tokens | null): boolean {
  return Boolean(tokens && Date.parse(tokens.refresh_expires_at) > Date.now())
}

async function remember(saved: Saved | null): Promise<void> {
  current = saved
  await keep.save(saved)
  setAuth(saved?.tokens ? {
    token: () => current?.tokens?.access_token ?? null,
    refresh,
  } : null)
}

/** Has this phone been bound to a person (an enrolment code was redeemed)? */
export async function bound(): Promise<boolean> {
  current ??= await keep.load()
  return Boolean(current?.device_id)
}

/** A new phone: its key is made, then the enrolment code binds it (S4). */
export async function enrol(code: string, kind: 'personal' | 'group_phone', appVersion: string): Promise<Device> {
  if (!key) throw new ApiError(0, 'no_device_key', 'Is phone par chaabi nahi bani.')
  const device = await call('post', '/enrolments/redeem', {
    body: { code, kind, public_key: (await key.ensure()).publicKey, app_version: appVersion }, anonymous: true,
  })
  await remember({ device_id: device.id, tokens: null })
  return device
}

async function signed(deviceId: string): Promise<{ challenge: string; signature: string }> {
  if (!key) throw new ApiError(0, 'no_device_key', 'Is phone par chaabi nahi bani.')
  const { challenge } = await call('post', '/sessions/challenge', { body: { device_id: deviceId }, anonymous: true })
  // What identity.devices checks: "lekhasakhi:device:" and the challenge's bytes.
  return { challenge, signature: await key.sign('lekhasakhi:device:', fromB64url(challenge)) }
}

/** Sign in with the device key. Kept tokens still good are used as they are. */
export async function signIn(): Promise<boolean> {
  current ??= await keep.load()
  if (!current?.device_id) return false
  if (live(current.tokens)) {
    await remember(current)
    return true
  }
  const proof = await signed(current.device_id)
  const tokens = await call('post', '/sessions', { body: { device_id: current.device_id, ...proof }, anonymous: true })
  await remember({ ...current, tokens })
  return true
}

/** The access token expired: a new one with the refresh token and a fresh signature. */
export async function refresh(): Promise<boolean> {
  const saved = current
  if (!saved?.tokens) return false
  try {
    const proof = await signed(saved.device_id)
    const tokens = await call('post', '/sessions/refresh', {
      body: { refresh_token: saved.tokens.refresh_token, ...proof }, anonymous: true,
    })
    await remember({ ...saved, tokens })
    return true
  } catch {
    await remember({ ...saved, tokens: null })
    return false
  }
}

/** Sign out: the server ends the session, and the tokens are forgotten. The binding stays. */
export async function signOut(): Promise<void> {
  try {
    if (current?.tokens) await call('post', '/sessions/end')
  } finally {
    cachedMe = null
    await remember(current ? { ...current, tokens: null } : null)
  }
}

/** Who signed in last on this phone, as kept with the session: the app starts from it at once,
 *  offline too, and asks the server again in the background. */
export async function keptMe(): Promise<Me | null> {
  current ??= await keep.load()
  cachedMe ??= current?.me ?? null
  return cachedMe
}

/** Who is signed in (S1). Kept with the session, so the app knows its mode offline. */
export async function me(): Promise<Me> {
  try {
    cachedMe = await call('get', '/me')
    if (current?.device_id) await remember({ ...current, me: cachedMe })
  } catch (err) {
    if (!(err instanceof ApiError && err.status === 0)) throw err
    current ??= await keep.load()
    cachedMe ??= current?.me ?? null
    if (!cachedMe) throw err
  }
  return cachedMe
}

export interface AppConfig {
  config: Config
  phrases: Phrases
}

/** The server's settings and every fixed line, before the first screen. */
export async function loadConfig(): Promise<AppConfig> {
  const [config, phrases] = await Promise.all([call('get', '/config'), call('get', '/phrases')])
  return { config: config as unknown as Config, phrases: phrases as Phrases }
}

/** The consent notice, read to her before her details are saved. */
export function consentNotice(): Promise<ConsentNotice> {
  return call('get', '/consent-notice')
}

/** The server's settings: which speech, voice and LLM providers are running. */
export async function config(): Promise<Config> {
  return await call('get', '/config') as unknown as Config
}
