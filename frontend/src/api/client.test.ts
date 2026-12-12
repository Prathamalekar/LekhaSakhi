import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { call, download, limits, newKey, retryDelays, serverUnreachable, setAuth, upload, urlOf } from './client'
import { ApiError } from './errors'

interface Sent {
  url: string
  method: string
  headers: Headers
  body: string | undefined
}

/** A fake server: answers in order, and keeps what was sent. */
function serve(...answers: Array<Response | 'down'>) {
  const sent: Sent[] = []
  const fetch = vi.fn(async (url: string, init: RequestInit) => {
    sent.push({ url, method: init.method ?? 'GET', headers: new Headers(init.headers), body: init.body as string | undefined })
    const next = answers.shift()
    if (!next || next === 'down') throw new TypeError('Failed to fetch')
    return next
  })
  vi.stubGlobal('fetch', fetch)
  return sent
}

const json = (status: number, body: unknown) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
const refusal = (status: number, code: string) => json(status, { error: { code, message: code, speak: 'नहीं', show: 'Nahi' } })

beforeEach(() => {
  retryDelays.splice(0, retryDelays.length, 0, 0, 0)
  limits.unreachableMs = 0                   // each test starts not knowing the server is away
})
afterEach(() => { limits.unreachableMs = 30_000; limits.timeoutMs = 20_000 })
afterEach(() => { vi.unstubAllGlobals(); setAuth(null) })

describe('the contract client', () => {
  it('fills the path, drops empty query values and puts /api/v1 in front', () => {
    expect(urlOf('/meetings/{meeting_id}/turns', { meeting_id: 'M 1' })).toBe('/api/v1/meetings/M%201/turns')
    expect(urlOf('/loans', undefined, { member_id: 'S1', x: undefined, y: null })).toBe('/api/v1/loans?member_id=S1')
    expect(() => urlOf('/turns/{turn_id}', {})).toThrow('turn_id')
  })

  it('sends a write with a fresh Idempotency-Key the server accepts, and a read without one', async () => {
    const sent = serve(json(200, { id: 'T1' }), json(200, []))
    await call('post', '/turns/{turn_id}/confirm', { path: { turn_id: 'T1' }, body: { said: 'हाँ' } })
    await call('get', '/meetings')
    expect(sent[0].method).toBe('POST')
    expect(sent[0].headers.get('Idempotency-Key')).toMatch(/^[A-Za-z0-9_.:-]{8,100}$/)
    expect(sent[0].headers.get('Content-Type')).toBe('application/json')
    expect(JSON.parse(sent[0].body!)).toEqual({ said: 'हाँ' })
    expect(sent[1].headers.get('Idempotency-Key')).toBeNull()
    expect(newKey()).not.toBe(newKey())
  })

  it('uploads a file as form data: no JSON type, the token and an Idempotency-Key like any write', async () => {
    const sent: Array<{ init: RequestInit }> = []
    vi.stubGlobal('fetch', vi.fn(async (_url: string, init: RequestInit) => { sent.push({ init }); return json(200, { added: 2, known: 0 }) }))
    setAuth({ token: () => 'ACCESS', refresh: async () => true })
    const form = new FormData()
    form.append('file', new Blob(['date,amount\n'], { type: 'text/csv' }), 'statement.csv')
    const out = await upload('/bank/accounts/{account_id}/statement', { path: { account_id: 'A1' } }, form)
    const headers = new Headers(sent[0].init.headers)
    expect(out).toEqual({ added: 2, known: 0 })
    expect(sent[0].init.body).toBe(form)
    expect(headers.get('Content-Type')).toBeNull()
    expect(headers.get('Authorization')).toBe('Bearer ACCESS')
    expect(headers.get('Idempotency-Key')).toMatch(/^[A-Za-z0-9_.:-]{8,100}$/)
  })

  it('carries the token when signed in, and none in the browser', async () => {
    const sent = serve(json(200, {}), json(200, {}))
    await call('get', '/me')
    setAuth({ token: () => 'ACCESS', refresh: async () => true })
    await call('get', '/me')
    expect(sent[0].headers.get('Authorization')).toBeNull()
    expect(sent[1].headers.get('Authorization')).toBe('Bearer ACCESS')
  })

  it('on a 401 refreshes once and sends the write again under the same key', async () => {
    let token = 'OLD'
    const refresh = vi.fn(async () => { token = 'NEW'; return true })
    setAuth({ token: () => token, refresh })
    const sent = serve(refusal(401, 'token_expired'), json(200, { ok: true }))
    await call('post', '/money/resume')
    expect(refresh).toHaveBeenCalledTimes(1)
    expect(sent[1].headers.get('Authorization')).toBe('Bearer NEW')
    expect(sent[1].headers.get('Idempotency-Key')).toBe(sent[0].headers.get('Idempotency-Key'))
  })

  it('a refresh that fails gives the 401 back, to sign in again', async () => {
    setAuth({ token: () => 'OLD', refresh: async () => false })
    serve(refusal(401, 'token_expired'))
    await expect(call('get', '/me')).rejects.toMatchObject({ status: 401, code: 'token_expired' })
  })

  it('tries a read again after no answer or a 5xx, up to three times', async () => {
    const sent = serve('down', json(500, {}), json(502, {}), json(200, [{ id: 'M1' }]))
    await expect(call('get', '/meetings')).resolves.toEqual([{ id: 'M1' }])
    expect(sent).toHaveLength(4)
    serve('down', 'down', 'down', 'down')
    await expect(call('get', '/meetings')).rejects.toMatchObject({ status: 0, code: 'offline' })
  })

  it('never tries again a 4xx, a 503 or a write', async () => {
    let sent = serve(refusal(409, 'meeting_not_open'))
    await expect(call('get', '/meetings')).rejects.toBeInstanceOf(ApiError)
    expect(sent).toHaveLength(1)
    sent = serve(refusal(503, 'stt_not_running'))
    await expect(call('get', '/meetings')).rejects.toMatchObject({ status: 503 })
    expect(sent).toHaveLength(1)
    sent = serve('down')
    await expect(call('post', '/money/resume')).rejects.toMatchObject({ code: 'offline' })
    expect(sent).toHaveLength(1)
  })

  it('gives the server error as its spoken and shown line', async () => {
    serve(refusal(422, 'above_limit'))
    const err = await call('get', '/meetings').catch((e: unknown) => e) as ApiError
    expect(err.show).toBe('Nahi')
    expect(err.line()).toEqual({ speak: 'नहीं', show: 'Nahi' })
  })

  it('downloads a file with the token', async () => {
    setAuth({ token: () => 'ACCESS', refresh: async () => true })
    const sent = serve(new Response('a,b\n', { status: 200 }))
    const blob = await download('/meetings/{meeting_id}/export.csv', { path: { meeting_id: 'M1' } })
    expect(await blob.text()).toBe('a,b\n')
    expect(sent[0].headers.get('Authorization')).toBe('Bearer ACCESS')
  })

  it('just after finding no server, a read is tried once; an answer clears it', async () => {
    limits.unreachableMs = 30_000
    let sent = serve('down', 'down', 'down', 'down')
    await expect(call('get', '/me')).rejects.toMatchObject({ status: 0 })
    expect(sent).toHaveLength(4)                // not known yet: three retries
    expect(serverUnreachable()).toBe(true)
    sent = serve('down')
    await expect(call('get', '/me')).rejects.toMatchObject({ status: 0 })
    expect(sent).toHaveLength(1)                // known: tried once, at once
    sent = serve(json(200, { name: 'Sunita' }))
    await call('get', '/me')
    expect(serverUnreachable()).toBe(false)
    expect(serverUnreachable(Date.now() + 60_000)).toBe(false)
  })

  it('a request with no answer in time counts as no network', async () => {
    limits.timeoutMs = 20
    vi.stubGlobal('fetch', vi.fn((_url: string, init: RequestInit) => new Promise((_resolve, reject) => {
      init.signal?.addEventListener('abort', () => reject(new DOMException('timed out', 'TimeoutError')))
    })))
    await expect(call('post', '/sessions/end')).rejects.toMatchObject({ status: 0, code: 'offline' })
  })
})
