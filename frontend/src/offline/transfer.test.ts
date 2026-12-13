import { describe, expect, it } from 'vitest'
import { transferCsv, transferTotals } from '../flow/transferCsv'
import { concat, utf8 } from './canonical'
import { appendEvent, type Phone } from './log'
import { CAMERA_FRAME_CHARS, fromFrames, QrError } from './qrFrames'
import { memoryStorage } from './storage'
import { check, eventsToSend, joinParts, makeReceiver, partsFor, receiverKey, sealFor, type Transfer } from './transfer'

const DEVICE = '01JE0000000000000000000000'
const GROUP = '01JD0000000000000000000000'
const MEETING = '01JF0000000000000000000000'
const SITA = '01JG0000000000000000000001'
const TURN = '01JH0000000000000000000001'

async function phone(): Promise<Phone> {
  const pair = await crypto.subtle.generateKey({ name: 'ECDSA', namedCurve: 'P-256' }, false, ['sign', 'verify'])
  return {
    storage: memoryStorage(), deviceId: DEVICE, groupId: GROUP,
    signer: { sign: async (prefix, data) => {
      const sig = new Uint8Array(await crypto.subtle.sign({ name: 'ECDSA', hash: 'SHA-256' }, pair.privateKey, concat(utf8(prefix), data)))
      let t = ''; for (const b of sig) t += String.fromCharCode(b)
      return btoa(t).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
    } },
  }
}

/** A short meeting: Sita's turn of ₹150 (she said haan), one deposit, and a line of discussion. */
async function meeting(p: Phone) {
  await appendEvent(p, 'meeting.started', { meeting_id: MEETING, date: '2026-12-13' }, { meetingId: MEETING })
  await appendEvent(p, 'turn.started', { turn_id: TURN, member_id: SITA }, { meetingId: MEETING })
  await appendEvent(p, 'turn.recorded', { turn_id: TURN, savings: 100, repayment: 50, fine: 0 }, { meetingId: MEETING })
  await appendEvent(p, 'turn.confirmed', { turn_id: TURN }, { meetingId: MEETING })
  await appendEvent(p, 'group_transaction.added', { row_id: '01JK0000000000000000000001', kind: 'bank_deposit', amount: 500,
    purpose: '=SUM(A1)' }, { meetingId: MEETING })
  await appendEvent(p, 'utterance.recorded', { utterance_id: '01JM0000000000000000000001', text: 'Agli baar, "jaldi" aana',
    member_id: SITA }, { meetingId: MEETING })
  return eventsToSend(await p.storage.events())
}

const base = { group_id: GROUP, device_id: DEVICE, made_at: '2026-12-13T18:00:00+05:30',
  names: { [SITA]: ['सीता', 'Sita'] as [string, string] } }

describe('data by QR', () => {
  it('only the screen that showed its key opens the frames, and every event checks out', async () => {
    const p = await phone()
    const events = await meeting(p)
    const admin = await makeReceiver()
    expect(admin.keyFrames).toHaveLength(1)
    const key = receiverKey(await fromFrames(admin.keyFrames))
    const [frames] = await partsFor(key, base, events)
    expect(frames.join('')).not.toContain('Sita')           // what a camera in the room sees
    // small frames, so a laptop's webcam can read them off the phone's screen
    expect(frames.every((f) => f.length <= CAMERA_FRAME_CHARS + 20)).toBe(true)
    const got = await admin.open(await fromFrames(frames))
    expect(got.events).toHaveLength(6)
    expect(await check(got)).toEqual([])
    const stranger = await makeReceiver()
    await expect(stranger.open(await fromFrames(frames))).rejects.toBeInstanceOf(QrError)
  })

  it('a changed amount or a broken chain is caught on the admin screen', async () => {
    const p = await phone()
    const events = await meeting(p)
    const t: Transfer = { ...base, part: 1, parts: 1, events }
    const changed = structuredClone(t)
    changed.events[2].body.savings = 1000
    expect(await check(changed)).toEqual(['3: hash'])
    const relinked = structuredClone(t)
    relinked.events[3].prev_hash = '0'.repeat(64)
    expect(await check(relinked)).toContain('4: hash')
  })

  it('a long meeting goes in parts, and the parts join back in order', async () => {
    const p = await phone()
    for (let i = 0; i < 500; i++) {
      await appendEvent(p, 'utterance.recorded', { utterance_id: `01JM${String(i).padStart(22, '0')}`,
        text: `Baat ${i}: ${crypto.randomUUID()}` }, { meetingId: MEETING })
    }
    const events = eventsToSend(await p.storage.events())
    const admin = await makeReceiver()
    const key = receiverKey(await fromFrames(admin.keyFrames))
    const parts = await partsFor(key, base, events)
    expect(parts.length).toBeGreaterThan(1)
    for (const frames of parts) expect(frames.length).toBeLessThanOrEqual(99)
    const opened = await Promise.all([...parts].reverse().map(async (f) => admin.open(await fromFrames(f))))
    const joined = joinParts(opened)!
    expect(joined.events.map((e) => e.seq)).toEqual(events.map((e) => e.seq))
    expect(await check(joined)).toEqual([])
  })

  it('what still waits goes with its whole meeting; with nothing waiting, the last meeting goes', async () => {
    const p = await phone()
    await meeting(p)
    const all = await p.storage.events()
    const answered = all.map((e, i) => ({ ...e, status: i < 3 ? 'accepted' as const : 'waiting' as const }))
    expect(eventsToSend(answered)).toHaveLength(6)
    expect(eventsToSend(answered.map((e) => ({ ...e, status: 'accepted' as const })))).toHaveLength(6)
    expect(eventsToSend([])).toEqual([])
  })

  it('a phone never takes another QR as the admin key', async () => {
    await expect(sealFor('not-a-key', { ...base, part: 1, parts: 1, events: [] })).rejects.toThrow()
    expect(() => receiverKey({ t: 'ls.data', v: 1 })).toThrow(QrError)
  })
})

describe('the CSV from carried events', () => {
  it('has each turn with her name and haan, the group money, and the discussion; formulas stay text', async () => {
    const events = await meeting(await phone())
    const csv = transferCsv(events, base.names)
    const lines = csv.trim().split('\r\n')
    expect(lines[0]).toBe('date,meeting,type,member,savings,repayment,fine,amount,detail,haan')
    expect(lines[1]).toBe(`2026-12-13,${MEETING},turn,Sita,100,50,0,150,,haan`)
    expect(lines[2]).toBe(`2026-12-13,${MEETING},bank_deposit,,,,,500,'=SUM(A1),baaki`)
    expect(lines[3]).toBe(`2026-12-13,${MEETING},baatcheet:discussion,Sita,,,,,"Agli baar, ""jaldi"" aana",`)
    expect(transferTotals(events)).toEqual({ turns: 1, confirmed: 1, rupees: 150, said: 1 })
  })
})
