// A2's "done when", against a real server (docs/ANDROID_APP.md, A2): a whole meeting made on the
// group phone with no network, its office bearers signing by QR, is sent at once and leaves the
// books as the server would make them online; sent again, every answer is "duplicate" and the
// books do not move.
//
// It needs a server of its own, with an empty database, DEV_SIGN_IN=true and SEED_ON_START=true,
// and runs only when SYNC_SERVER_URL names it (scripts/live-sync.sh starts one and runs this).
import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest'
import { call, setAuth } from '../api/client'
import { webDeviceKey } from '../native/webDeviceKey'
import { useGroupPhone } from '../store/groupPhone'
import * as meetingStore from '../store/meeting'
import { enrol, memoryKeep, signIn, useDevice } from '../store/session'
import { Authenticator } from '../testing/authenticator'
import { b64url } from './canonical'
import { cashAwaitingApproval, expectedCash } from './local'
import { appendEvent, envelopeOf, type Phone } from './log'
import { addOfflineSignature, answerQr, askFor, askQr, askRequestOptions, offlineChallenge, readAnswer, readAsk } from './offlineSign'
import { fromFrames, toFrames } from './qrFrames'
import { flushOutbox } from './outbox'
import { pullChanges } from './pull'
import { memoryStorage } from './storage'
import { newId } from './ids'
import type { Json, StoredEvent } from './types'

const SERVER = process.env.SYNC_SERVER_URL ?? ''
const POSTS = ['president', 'secretary', 'treasurer'] as const
type Post = typeof POSTS[number]
const OFFICE_BEARERS: Record<Post, string> = { president: 'Sunita', secretary: 'Kamla', treasurer: 'Rekha' }

/** The date in India, as the server's today() gives it. */
const todayInIndia = () => new Date(Date.now() + 5.5 * 3600_000).toISOString().slice(0, 10)

describe.skipIf(!SERVER)('a meeting made offline, synced to a real server', () => {
  const realFetch = globalThis.fetch
  const bearer = {} as Record<Post, { person: string; phone: Authenticator }>
  let phone: Phone
  let members: Array<{ id: string; name_roman: string }>
  let offline = false                                 // the network, cut and restored by the tests

  beforeAll(async () => {
    vi.stubGlobal('fetch', (url: string, init?: RequestInit) =>
      offline ? Promise.reject(new TypeError('Failed to fetch')) : realFetch(SERVER + url, init))

    // Set up as the local development user (no token): the office bearers, each with a passkey on
    // her own phone, and the bookkeeper whose name the group phone is in.
    const group = await call('get', '/group')
    members = group.members
    const ids = Object.fromEntries(members.map((m) => [m.name_roman, m.id]))
    const set = await call('put', '/office-bearers', {
      body: Object.fromEntries(POSTS.map((p) => [p, ids[OFFICE_BEARERS[p]]])) as never,
    })
    for (const ob of set.office_bearers) {
      const post = ob.role as Post
      const authenticator = new Authenticator()
      const options = await call('post', '/people/{person_id}/passkeys/options', { path: { person_id: ob.person_id } })
      await call('post', '/people/{person_id}/passkeys', {
        path: { person_id: ob.person_id },
        body: { credential: await authenticator.create(options as never) as never },
      })
      bearer[post] = { person: ob.person_id, phone: authenticator }
    }
    const keeper = (await call('post', '/people', { body: { name: 'Lata' } })).id
    await call('post', '/people/{person_id}/roles', { path: { person_id: keeper }, body: { role: 'bookkeeper' } })
    const { code } = await call('post', '/enrolments', { body: { person_id: keeper, kind: 'group_phone' } })

    // The group phone: its key is made, the code binds it, and it signs in with the key.
    const key = await webDeviceKey()
    useDevice(key, memoryKeep())
    const device = await enrol(code, 'group_phone', '1.0.0')
    expect(await signIn()).toBe(true)
    phone = { storage: memoryStorage(), signer: key, deviceId: device.id, groupId: group.id }
  })

  afterAll(() => {
    useGroupPhone(null)
    setAuth(null)
    vi.unstubAllGlobals()
  })

  /** She scans the group phone's QR, touches her fingerprint, and her answer comes back by QR:
   *  both ways through the real frames (compressed, split, CRC-checked) and the real request. */
  async function signs(post: Post, subject: StoredEvent, meetingId: string): Promise<StoredEvent> {
    const ask = askFor(subject)
    const shown = await toFrames(askQr(ask, phone.groupId, { speak: 'बैठक', show: 'Baithak' }) as unknown as Json)
    const scanned = readAsk(await fromFrames(shown))                                   // on her phone
    const options = await askRequestOptions(scanned, 'localhost')
    expect(options.challenge).toBe(b64url(await offlineChallenge(ask.subject_hash, ask.nonce, ask.issued_at)))
    const credential = await bearer[post].phone.get(options as never)
    const back = await toFrames(answerQr(scanned, { person_id: bearer[post].person, decision: 'approve', credential }) as unknown as Json)
    return addOfflineSignature(phone, ask, readAnswer(await fromFrames(back), ask), meetingId)   // on the group phone
  }

  it('leaves the books as online would, and a second send changes nothing', async () => {
    await pullChanges(phone)                                    // the last sync before the meeting
    const snapshot = await phone.storage.cache<{ dues: Array<{ member_id: string; savings: number }> }>('snapshot')
    const dues = Object.fromEntries(snapshot!.dues.map((d) => [d.member_id, d.savings]))
    const bearerIds = new Set(POSTS.map((p) => members.find((m) => m.name_roman === OFFICE_BEARERS[p])!.id))
    const [first, second] = members.filter((m) => !bearerIds.has(m.id)).map((m) => m.id)

    // No network from here until the flush: every write is an event in the phone's log.
    const meetingId = newId()
    const add = (type: Parameters<typeof appendEvent>[1], body: Json) => appendEvent(phone, type, body, { meetingId })
    const started = await add('meeting.started', { meeting_id: meetingId, date: todayInIndia() })
    for (const post of POSTS) await signs(post, started, meetingId)
    await add('attendance.marked', { marks: [...bearerIds, first, second].map((member_id) => ({ member_id, present: true })) })
    for (const member of [first, second]) {
      const turn = newId()
      await add('turn.started', { turn_id: turn, member_id: member })
      await add('turn.recorded', { turn_id: turn, savings: dues[member] + 7 })      // a wrong hearing...
      await add('turn.corrected', { turn_id: turn, field: 'savings', amount: dues[member], reason: 'galat suna' })
      await add('turn.confirmed', { turn_id: turn, said: 'हाँ' })                      // ...put right before "haan"
    }
    const grant = newId()
    await add('group_transaction.added', { row_id: grant, kind: 'grant', amount: 500, purpose: 'block se madad' })
    await add('group_transaction.answered', { row_id: grant, said: 'हाँ' })
    const expense = newId()
    await add('group_transaction.added', { row_id: expense, kind: 'expense', amount: 40, purpose: 'chai aur register' })
    const answered = await add('group_transaction.answered', { row_id: expense, said: 'हाँ' })
    await signs('president', answered, meetingId)
    await signs('treasurer', answered, meetingId)
    const expected = await expectedCash(phone, meetingId) + await cashAwaitingApproval(phone, meetingId)
    expect(expected).toBe(dues[first] + dues[second] + 500 - 40)
    await add('cash.counted', { counted: expected })
    const seal = await add('meeting.seal_requested', {})
    for (const post of POSTS) await signs(post, seal, meetingId)

    // Back online: one flush sends it all, and every event is accepted.
    const events = await phone.storage.events()
    const sent = await flushOutbox(phone)
    const refused = (await phone.storage.events()).filter((e) => e.status !== 'accepted')
    expect(refused.map((e) => [e.type, e.error_code])).toEqual([])
    expect(sent).toMatchObject({ sent: events.length, accepted: events.length, stopped: null })

    // The server agrees with what the phone said, and its own books check passes.
    const meeting = await call('get', '/meetings/{meeting_id}', { path: { meeting_id: meetingId } })
    expect(meeting.status).toBe('sealed')
    const summary = await call('get', '/meetings/{meeting_id}/summary', { path: { meeting_id: meetingId } })
    expect(summary.expected_cash).toBe(expected)
    expect((await call('get', '/books/check')).ok).toBe(true)
    const before = await call('get', '/ledger/trial-balance')

    // Sent again, as a phone does when it never heard the answer: all duplicates, books unmoved.
    const again = await call('post', '/sync/events', { body: { device_id: phone.deviceId, events: events.map(envelopeOf) as never } })
    expect(new Set(again.results.map((r) => r.status))).toEqual(new Set(['duplicate']))
    expect(await call('get', '/ledger/trial-balance')).toEqual(before)

    // And the feed brings the phone's cache up to the sealed meeting.
    await pullChanges(phone)
    expect((await phone.storage.sync())?.cursor).toBeGreaterThan(0)
  })

  it('the store on the group phone: a meeting with no network says what the server says later', async () => {
    useGroupPhone(phone)
    await pullChanges(phone)                                        // the last sync: snapshot with positions
    const snapshot = await phone.storage.cache<{ dues: Array<{ member_id: string; savings: number }> }>('snapshot')
    const dues = Object.fromEntries(snapshot!.dues.map((d) => [d.member_id, d.savings]))
    const bearerIds = new Set(POSTS.map((p) => members.find((m) => m.name_roman === OFFICE_BEARERS[p])!.id))
    const [first, second] = members.filter((m) => !bearerIds.has(m.id)).map((m) => m.id)

    offline = true                                                  // the meeting runs with no network
    const opened = await meetingStore.startMeeting({ date: todayInIndia(), startNew: true })
    expect(opened.status).toBe('opening')
    const started = (await phone.storage.events(opened.id)).find((e) => e.type === 'meeting.started')!
    for (const post of POSTS) await signs(post, started, opened.id)
    expect((await meetingStore.meeting(opened.id)).status).toBe('open')
    await meetingStore.markPresent(opened.id, members.map((m) => m.id), members.map((m) => m.id))

    for (const [member, wrongFirst] of [[first, false], [second, true]] as const) {
      const turn = await meetingStore.startTurn(opened.id, member)
      expect(turn.dues.line.speak).toContain('जी')
      const said = wrongFirst ? `${dues[member] + 7} बचत` : `${dues[member]} बचत`
      const out = await meetingStore.understand({ meeting_id: opened.id, member_id: member, expect: 'amounts',
        alternatives: [{ text: said, confidence: 0.9 }], source: 'browser' })
      expect(out.savings).toBe(wrongFirst ? dues[member] + 7 : dues[member])
      let tx = await meetingStore.recordTurn(turn.id, { savings: out.savings ?? 0, repayment: out.repayment ?? 0, fine: out.fine ?? 0 },
        { transcript: said, alternatives: [{ text: said, confidence: 0.9 }], source: 'browser' })
      if (wrongFirst) {
        const fixed = await meetingStore.correctTurn(turn.id, 'savings', dues[member])
        tx = fixed.pending!
      }
      expect(tx.read_back.speak).toContain(String(dues[member]) === '100' ? 'सौ' : 'रुपये')
      await expect(meetingStore.confirmTurn(turn.id, 'नहीं')).rejects.toMatchObject({ code: 'said_no' })
      expect((await meetingStore.confirmTurn(turn.id, 'हाँ')).line.show).toBeTruthy()
    }
    const local = await meetingStore.summary(opened.id)
    expect(local.expected_cash).toBe(dues[first] + dues[second])
    const count = await meetingStore.countCash(opened.id, { counted: local.expected_cash })
    expect(count.matches).toBe(true)

    offline = false                                                 // back online: the outbox sends it all
    await flushOutbox(phone, Date.now() + 10 * 60_000)
    const notAccepted = (await phone.storage.events(opened.id)).filter((e) => e.status !== 'accepted')
    expect(notAccepted.map((e) => [e.type, e.error_code])).toEqual([])
    const server = await meetingStore.summary(opened.id)
    expect(server.expected_cash).toBe(local.expected_cash)
    for (const member of [first, second]) {
      const mine = (s: typeof server) => s.members.find((m) => m.member_id === member)!
      expect([mine(server).status, mine(server).savings]).toEqual([mine(local).status, mine(local).savings])
    }
    expect((await call('get', '/books/check')).ok).toBe(true)
  }, 30_000)
})
