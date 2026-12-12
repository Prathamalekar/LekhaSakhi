import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { call, limits, retryDelays } from '../api/client'
import * as session from './session'

interface Sent { url: string; method: string; auth: string | null; body: unknown }

/** A fake server keyed by "METHOD path". */
function serve(routes: Record<string, (body: unknown) => Response>) {
  const sent: Sent[] = []
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit) => {
    const method = init.method ?? 'GET'
    const body = init.body ? JSON.parse(init.body as string) : undefined
    sent.push({ url, method, auth: new Headers(init.headers).get('Authorization'), body })
    const route = routes[`${method} ${url}`]
    if (!route) throw new TypeError('Failed to fetch')
    return route(body)
  }))
  return sent
}

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status })
const later = (minutes: number) => new Date(Date.now() + minutes * 60_000).toISOString()
const tokens = (access: string, refreshMinutes = 60) => ({
  access_token: access, access_expires_at: later(10), refresh_token: `R-${access}`, refresh_expires_at: later(refreshMinutes),
  person_id: 'P1', device_id: 'D1', token_type: 'Bearer',
})
const me = { person_id: 'P1', name: 'Sunita', group_id: 'G1', member_id: 'S1', roles: [], admin: false, device: { id: 'D1', kind: 'group_phone' } }

const key: session.DeviceKey = {
  ensure: async () => ({ publicKey: 'PUBLIC' }),
  sign: async (prefix, data) => `signed:${prefix}${new TextDecoder().decode(data)}`,
}

beforeEach(() => {
  retryDelays.splice(0, retryDelays.length, 0, 0, 0)
  limits.unreachableMs = 0                   // each test starts not knowing the server is away
})
afterEach(() => { vi.unstubAllGlobals(); session.useDevice(null, session.memoryKeep()) })

describe('signing in on a phone', () => {
  it('a new phone redeems its code with its public key, then signs in with a signed challenge', async () => {
    const keep = session.memoryKeep()
    session.useDevice(key, keep)
    const sent = serve({
      'POST /api/v1/enrolments/redeem': () => json({ id: 'D1', kind: 'group_phone' }),
      'POST /api/v1/sessions/challenge': () => json({ challenge: 'Y2hhbGxlbmdlMQ', expires_in: 60 }),
      'POST /api/v1/sessions': () => json(tokens('A1')),
      'GET /api/v1/me': () => json(me),
    })
    expect(await session.bound()).toBe(false)
    await session.enrol('12345678', 'group_phone', '0.1.0')
    expect(sent[0].body).toEqual({ code: '12345678', kind: 'group_phone', public_key: 'PUBLIC', app_version: '0.1.0' })
    expect(await session.bound()).toBe(true)
    expect(await session.signIn()).toBe(true)
    expect(sent[2].body).toEqual({ device_id: 'D1', challenge: 'Y2hhbGxlbmdlMQ', signature: 'signed:lekhasakhi:device:challenge1' })
    await session.me()
    expect(sent[3].auth).toBe('Bearer A1')
    expect((await keep.load())?.tokens?.access_token).toBe('A1')
  })

  it('kept tokens still good are used without signing in again', async () => {
    const keep = session.memoryKeep()
    await keep.save({ device_id: 'D1', tokens: tokens('KEPT') })
    session.useDevice(key, keep)
    const sent = serve({ 'GET /api/v1/me': () => json(me) })
    expect(await session.signIn()).toBe(true)
    await session.me()
    expect(sent).toHaveLength(1)
    expect(sent[0].auth).toBe('Bearer KEPT')
  })

  it('an expired access token is refreshed with a new signature, and the call goes through', async () => {
    const keep = session.memoryKeep()
    await keep.save({ device_id: 'D1', tokens: tokens('OLD') })
    session.useDevice(key, keep)
    let first = true
    const sent = serve({
      'GET /api/v1/me': () => {
        if (first) { first = false; return json({ error: { code: 'token_expired', message: 'x' } }, 401) }
        return json(me)
      },
      'POST /api/v1/sessions/challenge': () => json({ challenge: 'Y2hhbGxlbmdlMg', expires_in: 60 }),
      'POST /api/v1/sessions/refresh': () => json(tokens('NEW')),
    })
    await session.signIn()
    await session.me()
    expect(sent.map((s) => `${s.method} ${s.url}`)).toEqual([
      'GET /api/v1/me', 'POST /api/v1/sessions/challenge', 'POST /api/v1/sessions/refresh', 'GET /api/v1/me'])
    expect(sent[2].body).toEqual({ refresh_token: 'R-OLD', challenge: 'Y2hhbGxlbmdlMg', signature: 'signed:lekhasakhi:device:challenge2' })
    expect(sent[3].auth).toBe('Bearer NEW')
  })

  it('offline, who she is comes from the kept copy', async () => {
    serve({ 'GET /api/v1/me': () => json(me) })
    await session.me()
    serve({})
    await expect(session.me()).resolves.toMatchObject({ person_id: 'P1' })
  })

  it('signing out ends the session and forgets the tokens, but the phone stays bound', async () => {
    const keep = session.memoryKeep()
    await keep.save({ device_id: 'D1', tokens: tokens('A1') })
    session.useDevice(key, keep)
    const sent = serve({ 'POST /api/v1/sessions/end': () => new Response(null, { status: 204 }), 'GET /api/v1/config': () => json({}) })
    await session.signIn()
    await session.signOut()
    expect(sent[0].auth).toBe('Bearer A1')
    expect(await keep.load()).toEqual({ device_id: 'D1', tokens: null })
    await call('get', '/config')
    expect(sent[1].auth).toBeNull()
  })

  it('a phone with no device key cannot enrol', async () => {
    session.useDevice(null, session.memoryKeep())
    await expect(session.enrol('12345678', 'personal', '0.1.0')).rejects.toMatchObject({ code: 'no_device_key' })
  })
})
