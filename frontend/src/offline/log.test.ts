import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { retryDelays } from '../api/client'
import { concat, fromB64url, fromHex, utf8 } from './canonical'
import { cashAwaitingApproval, expectedCash, isYes, localPosition } from './local'
import { appendEvent, envelopeHash, envelopeOf, EVENT_PREFIX, meetingLock, OfflineError, type Phone } from './log'
import { batches, flushOutbox, nextBackoff } from './outbox'
import { pullChanges } from './pull'
import { memoryStorage } from './storage'
import { FIRST_PREV_HASH, type StoredEvent } from './types'

const DEVICE = '01JE0000000000000000000000'
const GROUP = '01JD0000000000000000000000'
const MEETING = '01JF0000000000000000000000'

async function phone(): Promise<Phone & { publicKey: CryptoKey }> {
  // A key we can verify with: same as webDeviceKey, but the public half kept for the test.
  const pair = await crypto.subtle.generateKey({ name: 'ECDSA', namedCurve: 'P-256' }, false, ['sign', 'verify'])
  return {
    storage: memoryStorage(), deviceId: DEVICE, groupId: GROUP, publicKey: pair.publicKey,
    signer: { sign: async (prefix, data) => {
      const m = concat(utf8(prefix), data)
      const sig = new Uint8Array(await crypto.subtle.sign({ name: 'ECDSA', hash: 'SHA-256' }, pair.privateKey, m))
      let t = ''; for (const b of sig) t += String.fromCharCode(b)
      return btoa(t).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
    } },
  }
}

interface Sent { url: string; body: { device_id: string; events: StoredEvent[] } | undefined }

/** A fake server: each POST /sync/events gets the next answer function. */
function serve(...answers: Array<(events: StoredEvent[]) => Response | 'down'>) {
  const sent: Sent[] = []
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit) => {
    const body = init.body ? JSON.parse(init.body as string) : undefined
    sent.push({ url, body })
    const next = answers.shift()
    const out = next ? next(body?.events ?? []) : 'down'
    if (out === 'down') throw new TypeError('Failed to fetch')
    return out
  }))
  return sent
}
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status })
const all = (status: string, extra: object = {}) => (events: StoredEvent[]) =>
  json({ results: events.map((e) => ({ id: e.id, status, result: { ok: true }, ...extra })) })

beforeEach(() => { retryDelays.splice(0, retryDelays.length, 0, 0, 0) })
afterEach(() => { vi.unstubAllGlobals() })

describe('appendEvent', () => {
  it('chains, hashes and signs each event, and moves the outbox on', async () => {
    const p = await phone()
    const a = await appendEvent(p, 'meeting.started', { meeting_id: MEETING, date: '2026-12-10' }, { meetingId: MEETING })
    const b = await appendEvent(p, 'attendance.marked', { marks: [] }, { meetingId: MEETING })
    expect([a.seq, b.seq]).toEqual([1, 2])
    expect(a.prev_hash).toBe(FIRST_PREV_HASH)
    expect(b.prev_hash).toBe(a.hash)
    expect(await envelopeHash(b)).toBe(b.hash)
    const ok = await crypto.subtle.verify({ name: 'ECDSA', hash: 'SHA-256' }, p.publicKey,
      fromB64url(b.signature), concat(utf8(EVENT_PREFIX), fromHex(b.hash)))
    expect(ok).toBe(true)
    expect(await p.storage.outbox()).toMatchObject({ last_seq: 2, last_hash: b.hash })
    expect(b.status).toBe('waiting')
  })

  it('appends made at once still get seq 1, 2, 3 in order', async () => {
    const p = await phone()
    const made = await Promise.all([1, 2, 3].map((n) => appendEvent(p, 'utterance.recorded', { n }, { meetingId: MEETING })))
    expect(made.map((e) => e.seq).sort()).toEqual([1, 2, 3])
    const events = await p.storage.events()
    expect(events[2].prev_hash).toBe(events[1].hash)
  })

  it('an outbox row that fell behind the events never breaks the chain: the events win', async () => {
    const p = await phone()
    const a = await appendEvent(p, 'meeting.started', { meeting_id: MEETING, date: '2026-12-10' }, { meetingId: MEETING })
    const stale = await p.storage.outbox()
    const b = await appendEvent(p, 'attendance.marked', { marks: [] }, { meetingId: MEETING })
    const behind = { ...p, storage: { ...p.storage, outbox: async () => stale } }     // as a racing flush once left it
    const c = await appendEvent(behind, 'utterance.recorded', { n: 1 }, { meetingId: MEETING })
    expect([a.seq, b.seq, c.seq]).toEqual([1, 2, 3])
    expect(c.prev_hash).toBe(b.hash)
  })

  it('a flush only touches the retry fields, so it cannot wind seq back', async () => {
    const p = await phone()
    await appendEvent(p, 'meeting.started', { meeting_id: MEETING, date: '2026-12-10' }, { meetingId: MEETING })
    serve(all('accepted'))
    const flushing = flushOutbox(p)
    const b = await appendEvent(p, 'attendance.marked', { marks: [] }, { meetingId: MEETING })
    await flushing
    expect(await p.storage.outbox()).toMatchObject({ last_seq: 2, last_hash: b.hash, backoff_ms: 0 })
  })

  it('refuses money that is not whole rupees, and a meeting another phone holds', async () => {
    const p = await phone()
    await expect(appendEvent(p, 'turn.recorded', { savings: 12.5 })).rejects.toBeInstanceOf(OfflineError)
    await p.storage.setCache('snapshot', { meeting: { id: MEETING, device_id: '01JX0000000000000000000000' } })
    expect(await meetingLock(p, MEETING)).toBe('other')
    await expect(appendEvent(p, 'attendance.marked', { marks: [] }, { meetingId: MEETING })).rejects.toMatchObject({ code: 'meeting_locked' })
    await expect(appendEvent(p, 'proposal.consented', { proposal_id: 'X', said: 'हाँ' }, { meetingId: MEETING })).resolves.toBeTruthy()
    expect(await p.storage.events()).toHaveLength(1)
  })

  it('this phone holds the meeting it started', async () => {
    const p = await phone()
    expect(await meetingLock(p, MEETING)).toBe('none')
    await appendEvent(p, 'meeting.started', { meeting_id: MEETING, date: '2026-12-10' }, { meetingId: MEETING })
    expect(await meetingLock(p, MEETING)).toBe('mine')
  })
})

describe('flushOutbox', () => {
  it('sends waiting events in order and keeps each answer; a resend is a duplicate', async () => {
    const p = await phone()
    for (let i = 0; i < 3; i++) await appendEvent(p, 'utterance.recorded', { i }, { meetingId: MEETING })
    const sent = serve(all('accepted'))
    const r = await flushOutbox(p)
    expect(r).toMatchObject({ sent: 3, accepted: 3, waiting: 0, stopped: null })
    expect(sent[0].url).toBe('/api/v1/sync/events')
    expect(sent[0].body!.device_id).toBe(DEVICE)
    expect(sent[0].body!.events.map((e) => e.seq)).toEqual([1, 2, 3])
    expect(Object.keys(sent[0].body!.events[0]).sort()).toEqual(
      ['at', 'body', 'device_id', 'group_id', 'hash', 'id', 'meeting_id', 'prev_hash', 'seq', 'signature', 'type'])
    expect((await p.storage.events()).map((e) => e.status)).toEqual(['accepted', 'accepted', 'accepted'])
    serve()
    expect((await flushOutbox(p)).sent).toBe(0)                          // nothing left to send
  })

  it('no network: events stay waiting and the next try backs off', async () => {
    const p = await phone()
    await appendEvent(p, 'utterance.recorded', {}, { meetingId: MEETING })
    serve(() => 'down')
    const r = await flushOutbox(p, 1_000_000)
    expect(r).toMatchObject({ stopped: 'offline', waiting: 1 })
    const box = await p.storage.outbox()
    expect(box!.backoff_ms).toBe(1000)
    expect(box!.next_try_at).toBeGreaterThanOrEqual(1_001_000)
    expect((await flushOutbox(p, 1_000_100)).stopped).toBe('backoff')
    serve(all('accepted'))
    expect((await flushOutbox(p, 1_002_000)).accepted).toBe(1)
    expect((await p.storage.outbox())!.backoff_ms).toBe(0)
  })

  it('a refusal goes to attention; the events after it are sent again and go through', async () => {
    const p = await phone()
    for (let i = 0; i < 3; i++) await appendEvent(p, 'turn.confirmed', { i }, { meetingId: MEETING })
    const sent = serve(
      (events) => json({ results: [
        { id: events[0].id, status: 'accepted', result: {} },
        { id: events[1].id, status: 'refused', code: 'not_present', speak: 'नहीं', show: 'Nahi' },
        { id: events[2].id, status: 'refused', code: 'sync_after_refused' },
      ] }),
      all('accepted'),
    )
    const r = await flushOutbox(p)
    expect(r).toMatchObject({ accepted: 2, refused: 1, waiting: 0, stopped: null })
    expect(sent[1].body!.events.map((e) => e.seq)).toEqual([3])
    expect(await p.storage.attention()).toMatchObject([{ code: 'not_present', show: 'Nahi', type: 'turn.confirmed' }])
  })

  it('a refusal the server did not store blocks the chain until someone looks', async () => {
    const p = await phone()
    await appendEvent(p, 'utterance.recorded', {}, { meetingId: MEETING })
    await appendEvent(p, 'utterance.recorded', {}, { meetingId: MEETING })
    serve((events) => json({ results: [{ id: events[0].id, status: 'refused', code: 'sync_bad_signature' },
      { id: events[1].id, status: 'refused', code: 'sync_after_refused' }] }))
    expect(await flushOutbox(p)).toMatchObject({ stopped: 'blocked', refused: 1, waiting: 1 })
    expect((await p.storage.outbox())!.blocked).toBe('sync_bad_signature')
    expect((await flushOutbox(p)).stopped).toBe('blocked')
  })

  it('a duplicate of a refused event counts as refused', async () => {
    const p = await phone()
    await appendEvent(p, 'utterance.recorded', {}, { meetingId: MEETING })
    serve(all('duplicate', { first_status: 'refused', code: 'not_present' }))
    expect(await flushOutbox(p)).toMatchObject({ refused: 1, duplicate: 0 })
  })

  it('batches hold at most 50 events or 256 KB; backoff doubles up to five minutes', async () => {
    const p = await phone()
    for (let i = 0; i < 120; i++) await appendEvent(p, 'utterance.recorded', { i }, { meetingId: MEETING })
    const events = await p.storage.events()
    expect(batches(events).map((b) => b.length)).toEqual([50, 50, 20])
    const size = (b: StoredEvent[]) => b.reduce((n, e) => n + new TextEncoder().encode(JSON.stringify(envelopeOf(e))).length, 0)
    const small = batches(events, 50, 2000)
    expect(small.length).toBeGreaterThan(3)
    expect(small.every((b) => size(b) <= 2000)).toBe(true)
    expect(small.flat().map((e) => e.seq)).toEqual(events.map((e) => e.seq))
    expect(nextBackoff(0, 0)).toEqual({ backoff: 1000, wait: 1000 })
    expect(nextBackoff(4000, 0.5).backoff).toBe(8000)
    expect(nextBackoff(4 * 60 * 1000, 0).backoff).toBe(5 * 60 * 1000)
  })
})

describe('what the phone says before the server answers', () => {
  it('expected cash: confirmed turns (the last record, corrected before "haan") and cash in after "haan"', async () => {
    const p = await phone()
    const add = (type: Parameters<typeof appendEvent>[1], body: object) => appendEvent(p, type, body as never, { meetingId: MEETING })
    await add('turn.started', { turn_id: 'T1', member_id: 'S1' })
    await add('turn.recorded', { turn_id: 'T1', savings: 100, repayment: 500, fine: 0 })
    await add('turn.corrected', { turn_id: 'T1', field: 'repayment', amount: 400, reason: '' })
    await add('turn.confirmed', { turn_id: 'T1', said: 'हाँ' })
    await add('turn.started', { turn_id: 'T2', member_id: 'S2' })
    await add('turn.recorded', { turn_id: 'T2', savings: 100, repayment: 0, fine: 0 })   // never confirmed
    await add('group_transaction.added', { row_id: 'G1', kind: 'grant', amount: 2000, interest: 0, mode: 'cash' })
    await add('group_transaction.answered', { row_id: 'G1', said: 'हाँ' })
    await add('group_transaction.added', { row_id: 'G2', kind: 'expense', amount: 300, interest: 0, mode: 'cash' })
    await add('group_transaction.answered', { row_id: 'G2', said: 'हाँ' })                // a proposal: not yet
    expect(await expectedCash(p, MEETING)).toBe(100 + 400 + 2000)
    await add('group_transaction.added', { row_id: 'G3', kind: 'bank_withdrawal', amount: 1000, interest: 0, mode: 'cash' })
    await add('group_transaction.answered', { row_id: 'G3', said: 'हाँ' })
    await add('group_transaction.added', { row_id: 'G4', kind: 'expense', amount: 999, interest: 0, mode: 'cash' })
    await add('group_transaction.answered', { row_id: 'G4', said: 'नहीं' })               // cancelled
    expect(await cashAwaitingApproval(p, MEETING)).toBe(-300 + 1000)
    expect(isYes(' हाँ। ')).toBe(true)
    expect(isYes('नहीं')).toBe(false)
  })

  it('her position: the last sync, plus her savings here not yet answered, marked provisional', async () => {
    const p = await phone()
    expect(await localPosition(p, 'S1')).toBeNull()
    await p.storage.setCache('snapshot', { positions: [{ member_id: 'S2', savings_total: 900, loan: 0 }],
      dues: [{ member_id: 'S2', interest: 0, fines: 10, arrears: 20 }] })
    expect(await localPosition(p, 'S2')).toMatchObject({ savings_total: 900, fines_due: 30, provisional: false })
    await p.storage.setCache('position:S1', { savings_total: 1200, loan: 5000, interest_due: 50, fines_due: 0, as_of: '2026-12-01T00:00:00+05:30' })
    expect(await localPosition(p, 'S1')).toMatchObject({ savings_total: 1200, provisional: false })
    await appendEvent(p, 'turn.started', { turn_id: 'T1', member_id: 'S1' }, { meetingId: MEETING })
    await appendEvent(p, 'turn.recorded', { turn_id: 'T1', savings: 100, repayment: 0, fine: 0 }, { meetingId: MEETING })
    await appendEvent(p, 'turn.confirmed', { turn_id: 'T1', said: 'हाँ' }, { meetingId: MEETING })
    expect(await localPosition(p, 'S1')).toMatchObject({ savings_total: 1300, loan: 5000, provisional: true })
  })
})

describe('pullChanges', () => {
  it('reads the feed until it is empty, then the snapshot and the directory', async () => {
    const p = await phone()
    const urls: string[] = []
    vi.stubGlobal('fetch', vi.fn(async (url: string) => {
      urls.push(url)
      if (url.includes('cursor=0')) return json({ cursor: 5, more: true, changes: [{ entity: 'turn' }] })
      if (url.includes('cursor=5')) return json({ cursor: 7, more: false, changes: [{ entity: 'member' }] })
      if (url.includes('cursor=7')) return json({ cursor: 7, more: false, changes: [] })
      if (url.endsWith('/sync/snapshot')) return json({ cursor: 7, phrases_version: 'v1', meeting: null })
      if (url.endsWith('/directory')) return json({ version: 'd2', members: [] })
      if (url.endsWith('/phrases')) return json({ 'turn.ask_amount': 'कितने रुपये?' })
      throw new TypeError('Failed to fetch')
    }))
    const r = await pullChanges(p)
    expect(r).toEqual({ changes: 2, snapshot: true, directory: true })
    expect(urls.slice(0, 2)).toEqual(['/api/v1/sync/changes?cursor=0&limit=500', '/api/v1/sync/changes?cursor=5&limit=500'])
    expect(await p.storage.sync()).toMatchObject({ cursor: 7, directory_version: 'd2', phrases_version: 'v1' })
    expect(await p.storage.cache('phrases')).toMatchObject({ 'turn.ask_amount': 'कितने रुपये?' })
    urls.length = 0
    await pullChanges(p)                                       // nothing new: one call, nothing reloaded
    expect(urls).toEqual(['/api/v1/sync/changes?cursor=7&limit=500'])
  })
})
