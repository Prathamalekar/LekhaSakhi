// The Android app's start (store/device.ts) with the browser's stand-ins for the phone: a
// WebCrypto key, an in-memory secure store and Node's SQLite for the encrypted database.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { limits, retryDelays } from '../api/client'
import { memorySecureStore } from '../native/secureStore'
import { webDeviceKey } from '../native/webDeviceKey'
import { nodeDb } from '../testing/nodeDb'
import * as device from './device'
import { groupPhone } from './groupPhone'
import * as session from './session'

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status })
const later = (minutes: number) => new Date(Date.now() + minutes * 60_000).toISOString()
const tokens = (access: string, refreshMinutes = 60) => ({
  access_token: access, access_expires_at: later(10), refresh_token: `R-${access}`, refresh_expires_at: later(refreshMinutes),
  person_id: 'P1', device_id: 'D1', token_type: 'Bearer',
})
const ME = { person_id: 'P1', name: 'Sunita', group_id: 'G1', member_id: 'S1', roles: [], admin: false, device: { id: 'D1', kind: 'group_phone' } }

function serve(routes: Record<string, () => Response>) {
  const sent: string[] = []
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit) => {
    const key = `${init.method ?? 'GET'} ${url.replace(/\?.*$/, '')}`
    sent.push(key)
    const route = routes[key]
    if (!route) throw new TypeError('Failed to fetch')
    return route()
  }))
  return sent
}

beforeEach(() => {
  retryDelays.splice(0, retryDelays.length, 0, 0, 0)
  limits.unreachableMs = 0                   // each test starts not knowing the server is away
})
afterEach(() => {
  device.stopGroupPhone()
  vi.unstubAllGlobals()
  session.useDevice(null, session.memoryKeep())
})

describe('the Android app starting', () => {
  it('the session is kept as one value in the secure store, "me" included', async () => {
    const store = memorySecureStore()
    const keep = device.keptIn(store)
    expect(await keep.load()).toBeNull()
    await keep.save({ device_id: 'D1', tokens: null, me: null })
    expect(JSON.parse((await store.get('session'))!)).toEqual({ device_id: 'D1', tokens: null, me: null })
    await keep.save(null)
    expect(await store.get('session')).toBeNull()
  })

  it('enrol, sign in, and next time with no network it still knows who it is', async () => {
    const store = memorySecureStore()
    const key = await webDeviceKey()
    device.useThisPhone(key, store)
    serve({
      'POST /api/v1/enrolments/redeem': () => json({ id: 'D1', kind: 'group_phone' }),
      'POST /api/v1/sessions/challenge': () => json({ challenge: 'Y2hhbGxlbmdlMQ', expires_in: 60 }),
      'POST /api/v1/sessions': () => json(tokens('A1', 0)),       // a refresh token that has run out
      'GET /api/v1/me': () => json(ME),
    })
    await session.enrol('12345678', 'group_phone', device.APP_VERSION)
    await session.signIn()
    expect((await session.me()).name).toBe('Sunita')

    // The app starts again in airplane mode: signing in needs the server, "me" does not.
    device.useThisPhone(key, store)
    serve({})
    expect(await session.bound()).toBe(true)
    await expect(session.signIn()).rejects.toMatchObject({ status: 0 })
    expect(await session.me()).toEqual(ME)
  })

  it('a meeting phone opens its log in the database and syncs; a phone with no device does not', async () => {
    device.useThisPhone(await webDeviceKey(), memorySecureStore())
    const sent = serve({})                                        // no network: syncing waits quietly
    expect(await device.startGroupPhone({ ...ME, device: null } as never, nodeDb())).toBeNull()
    expect(groupPhone()).toBeNull()
    const phone = await device.startGroupPhone(ME, nodeDb())
    expect(phone).toMatchObject({ deviceId: 'D1', groupId: 'G1' })
    expect(groupPhone()).toBe(phone)
    await device.syncNow(phone!)
    expect(sent.some((s) => s.startsWith('GET /api/v1/sync/changes'))).toBe(true)
    device.stopGroupPhone()
    expect(groupPhone()).toBeNull()
  })
})

describe('a browser bound with a code', () => {
  it('keeps only its device id: no tokens, no names', async () => {
    const store = memorySecureStore()
    const keep = device.onlyTheBinding(device.keptIn(store))
    const me = { person_id: 'P1', name: 'Meera', group_id: null, member_id: null, roles: [], admin: false, device: null }
    await keep.save({ device_id: '01M9Q73TPCW2AQE1PXEQWQTFBR', tokens: {
      access_token: 'a', refresh_token: 'r', access_expires_at: '2099-01-01T00:00:00Z', refresh_expires_at: '2099-01-01T00:00:00Z',
    } as never, me: me as never })
    expect(JSON.parse(await store.get('session') ?? '{}')).toEqual({ device_id: '01M9Q73TPCW2AQE1PXEQWQTFBR', tokens: null })
    expect(await keep.load()).toEqual({ device_id: '01M9Q73TPCW2AQE1PXEQWQTFBR', tokens: null })
  })

  it('refuses to keep anything that is not a device id', async () => {
    const store = memorySecureStore()
    const keep = device.onlyTheBinding(device.keptIn(store))
    await expect(keep.save({ device_id: '<script>', tokens: null })).rejects.toThrow()
    expect(await store.get('session')).toBeNull()
  })
})
