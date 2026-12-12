import { afterEach, describe, expect, it, vi } from 'vitest'
import * as meeting from './meeting'

interface Sent { method: string; url: string; body: unknown }

function serve(answer: unknown = {}) {
  const sent: Sent[] = []
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit) => {
    sent.push({ method: init.method ?? 'GET', url, body: init.body ? JSON.parse(init.body as string) : undefined })
    return new Response(JSON.stringify(answer), { status: 200 })
  }))
  return sent
}

afterEach(() => { vi.unstubAllGlobals() })

describe('the meeting store: a turn on the new routes', () => {
  it('opens her turn, records what was heard, and confirms with her words', async () => {
    const sent = serve({ id: 'T1' })
    await meeting.startTurn('M1', 'S1')
    await meeting.recordTurn('T1', { savings: 100, repayment: 500 },
      { transcript: 'सौ बचत पाँच सौ किस्त', alternatives: [{ text: 'सौ बचत पाँच सौ किस्त', confidence: 0.9 }], source: 'browser' })
    await meeting.confirmTurn('T1', ' हाँ ')
    await meeting.correctTurn('T1', 'fine', 10)
    expect(sent.map((s) => `${s.method} ${s.url}`)).toEqual([
      'POST /api/v1/meetings/M1/turns', 'POST /api/v1/turns/T1/record', 'POST /api/v1/turns/T1/confirm', 'POST /api/v1/turns/T1/correct'])
    expect(sent[0].body).toEqual({ member_id: 'S1', paid_by_member_id: null })
    expect(sent[1].body).toEqual({ savings: 100, repayment: 500, fine: 0, transcript: 'सौ बचत पाँच सौ किस्त',
      alternatives: [{ text: 'सौ बचत पाँच सौ किस्त', confidence: 0.9 }], confidence: null, source: 'browser' })
    expect(sent[2].body).toEqual({ said: 'हाँ' })
    expect(sent[3].body).toEqual({ field: 'fine', amount: 10, reason: '' })
  })

  it('a keypad turn sends no transcript, and a tapped "haan" no words', async () => {
    const sent = serve({ id: 'T1' })
    await meeting.recordTurn('T1', { savings: 100 }, { source: 'keypad' })
    await meeting.confirmTurn('T1', '')
    expect(sent[0].body).toMatchObject({ savings: 100, repayment: 0, fine: 0, transcript: null, alternatives: [], source: 'keypad' })
    expect(sent[1].body).toEqual({ said: null })
  })

  it('attendance from the screen marks every member, present or absent', async () => {
    const sent = serve([])
    await meeting.markPresent('M1', ['A', 'B', 'C'], ['A', 'C'])
    expect(sent[0].url).toBe('/api/v1/meetings/M1/attendance/marks')
    expect(sent[0].body).toEqual({ marks: [
      { member_id: 'A', present: true }, { member_id: 'B', present: false }, { member_id: 'C', present: true }] })
  })

  it('group money in is recorded, then confirmed with her "haan"', async () => {
    const sent = serve({ id: 'G1' })
    await meeting.addGroupMoney('M1', { kind: 'grant', amount: 5000 }, 'हाँ')
    expect(sent.map((s) => s.url)).toEqual(['/api/v1/meetings/M1/group-transactions', '/api/v1/group-transactions/G1/confirm'])
    expect(sent[1].body).toEqual({ said: 'हाँ' })
  })
})
