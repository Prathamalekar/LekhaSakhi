// An approval by QR between the group phone and her own phone, with no network: the ask's frames,
// her fingerprint over the S3 challenge (a software passkey here), and her answer into the log.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { limits, retryDelays } from '../api/client'
import { webDeviceKey } from '../native/webDeviceKey'
import { b64url, fromB64url } from '../offline/canonical'
import { appendEvent, type Phone } from '../offline/log'
import { offlineChallenge } from '../offline/offlineSign'
import { memoryStorage } from '../offline/storage'
import { Authenticator } from '../testing/authenticator'
import { useGroupPhone as setGroupPhone } from './groupPhone'
import * as approvalByQr from './offlineApproval'
import * as session from './session'

const MEETING = '01JF0000000000000000000000'
const ME = { person_id: 'P-REKHA', name: 'Rekha', group_id: 'G', member_id: 'M-REKHA', roles: ['president'], admin: false,
  device: { id: 'D-REKHA', kind: 'personal' } }

let groupPhone: Phone
const passkey = new Authenticator()
const signed: string[] = []

beforeEach(async () => {
  retryDelays.splice(0, retryDelays.length, 0, 0, 0)
  limits.unreachableMs = 0
  vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('Failed to fetch') }))   // no network anywhere
  groupPhone = { storage: memoryStorage(), signer: await webDeviceKey(), deviceId: 'D-GROUP', groupId: 'G' }
  await appendEvent(groupPhone, 'meeting.started', { meeting_id: MEETING, date: '2026-12-11' }, { meetingId: MEETING })
  await passkey.create({ challenge: 'x', rp: { id: 'localhost' }, user: { id: b64url(new TextEncoder().encode('P-REKHA')) } })
  approvalByQr.setPasskeySigner(async (options) => {
    signed.push(String(options.challenge))
    return passkey.get(options as never)
  })
})

afterEach(() => {
  setGroupPhone(null)
  approvalByQr.setPasskeySigner(null)
  session.useDevice(null, session.memoryKeep())
  vi.unstubAllGlobals()
})

/** Signed in on a phone of this kind, as Rekha. */
async function signedIn(kind: 'personal' | 'group_phone'): Promise<void> {
  const keep = session.memoryKeep()
  await keep.save({ device_id: 'D-REKHA', tokens: null, me: { ...ME, device: { id: 'D-REKHA', kind } } as never })
  session.useDevice(null, keep)
}

/** Her own phone: signed in as Rekha, not the group phone. */
async function onHerPhone<T>(run: () => Promise<T>): Promise<T> {
  setGroupPhone(null)
  await signedIn('personal')
  try {
    return await run()
  } finally {
    setGroupPhone(groupPhone)
  }
}

describe('an approval by QR, with no network', () => {
  it('the ask is read on her phone, she signs the S3 challenge, and her yes goes in the group phone\'s log', async () => {
    setGroupPhone(groupPhone)
    const open = await approvalByQr.askOffline(MEETING, 'meeting.started', { number: 1 })
    expect(open.line.show).toBe('11 Dec ki baithak number 1 shuru karein.')

    const answer = await onHerPhone(async () => {
      const ask = await approvalByQr.readAskFrames(open.frames)
      expect(ask.speak).toBe(open.line.speak)
      return approvalByQr.answerAsk(ask, 'approve')
    })
    // Her passkey signed exactly the challenge the server will recompute.
    expect(fromB64url(signed.at(-1)!)).toEqual(await offlineChallenge(open.ask.subject_hash, open.ask.nonce, open.ask.issued_at))

    expect(await approvalByQr.takeAnswer(open, answer)).toEqual({ personId: 'P-REKHA', decision: 'approve' })
    const last = (await groupPhone.storage.events()).at(-1)!
    expect(last).toMatchObject({ type: 'signature.offline', status: 'waiting' })
    expect(last.body).toMatchObject({ subject_event_id: open.ask.subject_event_id, person_id: 'P-REKHA', nonce: open.ask.nonce })
    expect(await approvalByQr.offlineAnswers(MEETING, 'meeting.started')).toEqual({ approved: ['P-REKHA'], rejected: [] })
  })

  it('an answer to another ask, or the ask scanned back in, is refused with a reason to show', async () => {
    setGroupPhone(groupPhone)
    const first = await approvalByQr.askOffline(MEETING, 'meeting.started', { number: 1 })
    const second = await approvalByQr.askOffline(MEETING, 'meeting.started', { number: 1 })
    const answer = await onHerPhone(async () => approvalByQr.answerAsk(await approvalByQr.readAskFrames(first.frames), 'approve'))
    await expect(approvalByQr.takeAnswer(second, answer)).rejects.toMatchObject({ code: 'other_ask' })
    await expect(approvalByQr.takeAnswer(first, first.frames)).rejects.toMatchObject({ code: 'not_an_answer' })
    await expect(approvalByQr.takeAnswer(first, ['LS1:1/1:00000000:AAAA'])).rejects.toMatchObject({ code: 'qr_bad' })
  })

  it('the group phone never signs, and a no needs its reason', async () => {
    setGroupPhone(groupPhone)
    const open = await approvalByQr.askOffline(MEETING, 'meeting.started', { number: 1 })
    const ask = await approvalByQr.readAskFrames(open.frames)
    await signedIn('group_phone')
    await expect(approvalByQr.answerAsk(ask, 'approve')).rejects.toMatchObject({ code: 'group_phone_signs' })
    await onHerPhone(async () => {
      await expect(approvalByQr.answerAsk(ask, 'reject', ' ')).rejects.toMatchObject({ code: 'reason_needed' })
      const no = await approvalByQr.answerAsk(ask, 'reject', 'Sab log nahi aaye')
      setGroupPhone(groupPhone)
      expect(await approvalByQr.takeAnswer(open, no)).toEqual({ personId: 'P-REKHA', decision: 'reject' })
    })
    await expect(approvalByQr.readAskFrames(['not a frame'])).rejects.toMatchObject({ code: 'qr_incomplete' })
  })

  it('the passkeys\' site is the server\'s host', () => {
    expect(approvalByQr.rpId()).toBe('localhost')
  })

  it('her own phone signs even while it keeps the meeting\'s log (she runs the meeting on it)', async () => {
    setGroupPhone(groupPhone)
    const open = await approvalByQr.askOffline(MEETING, 'meeting.started', { number: 1 })
    await signedIn('personal')
    const answer = await approvalByQr.answerAsk(await approvalByQr.readAskFrames(open.frames), 'approve')
    expect(await approvalByQr.takeAnswer(open, answer)).toEqual({ personId: 'P-REKHA', decision: 'approve' })
  })
})
