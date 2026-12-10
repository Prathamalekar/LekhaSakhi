import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { retryDelays } from '../api/client'
import { webDeviceKey } from '../native/webDeviceKey'
import { memoryStorage } from '../offline/storage'
import type { Phone } from '../offline/log'
import { readBack } from '../voice/readback'
import { knownOffline, useGroupPhone } from './groupPhone'
import * as meetingStore from './meeting'

const SUNITA = '01JD000000000000000000000S'
const MEENA = '01JD000000000000000000000M'

async function groupPhone(): Promise<Phone> {
  const p: Phone = { storage: memoryStorage(), signer: await webDeviceKey(), deviceId: '01JE0000000000000000000000', groupId: '01JD0000000000000000000000' }
  await p.storage.setCache('snapshot', {
    group: { id: p.groupId, name: 'Jai Maa Durga', kind: 'shg' },
    members: [{ id: SUNITA, name_roman: 'Sunita', name_devanagari: 'सुनीता', status: 'active' },
      { id: MEENA, name_roman: 'Meena', name_devanagari: 'मीना', status: 'active' }],
    bylaws: { version: 1, effective_from: '2026-01-01', rules: { compulsory_savings: 100, loan_interest_percent_per_month: 1 } },
    meeting: null, dues_date: '2026-12-11',
    dues: [{ member_id: SUNITA, savings: 100, voluntary: 0, interest: 50, instalment: 550, fines: 0, arrears: 0, paid: {}, total: 650 },
      { member_id: MEENA, savings: 100, voluntary: 0, interest: 0, instalment: 0, fines: 0, arrears: 0, paid: {}, total: 100 }],
    positions: [{ member_id: SUNITA, savings_total: 1200, loan: 5000 }, { member_id: MEENA, savings_total: 900, loan: 0 }],
    proposals: [], phrases_version: 'v', cursor: 1,
  })
  return p
}

const down = () => vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('Failed to fetch') }))

beforeEach(() => { retryDelays.splice(0, retryDelays.length, 0, 0, 0) })
afterEach(() => { useGroupPhone(null); vi.unstubAllGlobals() })

describe('the meeting on the group phone, with no network', () => {
  it('a turn: her dues, the amounts understood and read back, "nahi" refused, "haan" saved', async () => {
    const p = await groupPhone()
    useGroupPhone(p)
    down()
    const m = await meetingStore.startMeeting({ date: '2026-12-11' })
    expect(m.status).toBe('opening')
    const turn = await meetingStore.startTurn(m.id, SUNITA)
    expect(turn.dues.line.speak).toContain('सुनीता जी')
    expect(turn.dues.left).toBe(650)

    const out = await meetingStore.understand({ meeting_id: m.id, member_id: SUNITA, expect: 'amounts',
      alternatives: [{ text: 'सौ बचत, छह हज़ार किस्त', confidence: 0.9 }], source: 'browser' })
    expect([out.savings, out.repayment, out.unusual]).toEqual([1050, 5050, ['extra_kisht_to_bachat', 'savings_not_usual']])

    const tx = await meetingStore.recordTurn(turn.id, { savings: 100, repayment: 6000, fine: 0 }, { source: 'browser' })
    expect([tx.savings, tx.repayment]).toEqual([1050, 5050])          // kisht above loan + interest is her bachat
    expect(tx.read_back).toEqual(readBack(['सुनीता', 'Sunita'], 1050, 5050, null))
    await expect(meetingStore.confirmTurn(turn.id, 'नहीं')).rejects.toMatchObject({ code: 'said_no' })
    await expect(meetingStore.confirmTurn(turn.id, 'शायद')).rejects.toMatchObject({ code: 'say_again' })
    expect((await meetingStore.confirmTurn(turn.id, 'हाँ जी')).line.speak).toBeTruthy()

    const s = await meetingStore.summary(m.id)
    expect(s.expected_cash).toBe(6100)
    expect(s.members.find((x) => x.member_id === SUNITA)).toMatchObject({ status: 'confirmed', savings: 1050 })
    expect(s.members.find((x) => x.member_id === MEENA)).toMatchObject({ status: 'waiting' })
    expect((await p.storage.events()).every((e) => e.status === 'waiting')).toBe(true)
  })

  it('a correction before "haan" is read back again; the next turn sees what she paid', async () => {
    const p = await groupPhone()
    useGroupPhone(p)
    down()
    const m = await meetingStore.startMeeting({ date: '2026-12-11' })
    const turn = await meetingStore.startTurn(m.id, MEENA)
    await meetingStore.recordTurn(turn.id, { savings: 170 }, { source: 'keypad' })
    const fixed = await meetingStore.correctTurn(turn.id, 'savings', 100)
    expect(fixed.pending?.read_back).toEqual(readBack(['मीना', 'Meena'], 100, null, null))
    await meetingStore.confirmTurn(turn.id, 'हाँ')
    expect((await meetingStore.startTurn(m.id, MEENA)).dues.left).toBe(0)
  })

  it('a reachable server that refuses: the screen hears its reason at once', async () => {
    const p = await groupPhone()
    useGroupPhone(p)
    vi.stubGlobal('fetch', vi.fn(async (_url: string, init: RequestInit) => {
      const events = JSON.parse(init.body as string).events as Array<{ id: string }>
      return new Response(JSON.stringify({ results: events.map((e) => ({ id: e.id, status: 'refused', code: 'meeting_future',
        speak: 'आगे की तारीख की बैठक नहीं हो सकती।', show: 'Aage ki tareekh nahi.' })) }), { status: 200 })
    }))
    await expect(meetingStore.startMeeting({ date: '2027-01-01' })).rejects.toMatchObject({
      code: 'meeting_future', speak: 'आगे की तारीख की बैठक नहीं हो सकती।' })
    expect(await p.storage.attention()).toHaveLength(1)
  })

  it('once the outbox knows the server is away, reads do not wait for it', async () => {
    const p = await groupPhone()
    useGroupPhone(p)
    down()
    const m = await meetingStore.startMeeting({ date: '2026-12-11' })
    expect(await knownOffline(p)).toBe(true)
    const calls = (fetch as unknown as { mock: { calls: unknown[] } }).mock.calls.length
    await meetingStore.meeting(m.id)
    await meetingStore.group()
    expect((fetch as unknown as { mock: { calls: unknown[] } }).mock.calls.length).toBe(calls)
  })
})
