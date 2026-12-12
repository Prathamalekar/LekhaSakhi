import { describe, expect, it, vi } from 'vitest'
import { ApiError } from '../api/errors'
import type { Place } from '../flow/route'
import type { Decision } from './route'
import { ask, type SakhiDeps, type SakhiReply } from './sakhi'

const places: Place[] = ['khata', 'goals', 'loan_request']
const offlineDecision: Decision = { place: 'goals', by: 'rules', amount: null, online: false }

function deps(over: Partial<SakhiDeps> = {}): SakhiDeps {
  return {
    server: vi.fn(async (): Promise<SakhiReply> => ({ answer: { speak: 'ठीक', show: 'theek' }, via: 'gemini', model: 'm',
      open: null, pending: null, tools: [] })),
    offline: vi.fn(async () => offlineDecision),
    online: () => true,
    ...over,
  }
}

describe('ask Sakhi', () => {
  it('online, the server answers and the phone does not decide by itself', async () => {
    const d = deps()
    const out = await ask('meri bachat', places, 'm1', 'meet1', d)
    expect(out.kind).toBe('reply')
    expect(d.server).toHaveBeenCalledWith('meri bachat', places, 'm1', 'meet1')
    expect(d.offline).not.toHaveBeenCalled()
  })

  it('with no Gemini on the server, or Gemini busy, the phone decides', async () => {
    for (const via of ['not_set', 'busy'] as const) {
      const d = deps({ server: async () => ({ answer: { speak: '', show: '' }, via, model: null, open: null, pending: null, tools: [] }) })
      expect(await ask('lakshya kholo', places, null, null, d)).toEqual({ kind: 'offline', decision: offlineDecision, why: via })
    }
  })

  it('with no internet, the server is not asked at all; an unreachable server counts as none', async () => {
    const off = deps({ online: () => false })
    expect((await ask('lakshya kholo', places, null, null, off)).kind).toBe('offline')
    expect(off.server).not.toHaveBeenCalled()
    const lost = deps({ server: async () => { throw new ApiError(0, 'offline', 'offline') } })
    expect(await ask('lakshya kholo', places, null, null, lost)).toMatchObject({ kind: 'offline', why: 'no_internet' })
  })

  it('a server without Sakhi yet, or failing, leaves it to the phone', async () => {
    for (const status of [404, 405, 500, 503]) {
      const d = deps({ server: async () => { throw new ApiError(status, 'x', 'x') } })
      expect(await ask('lakshya kholo', places, null, null, d)).toMatchObject({ kind: 'offline', why: 'busy' })
    }
  })

  it('a refusal from the server is shown, not hidden behind the phone', async () => {
    const d = deps({ server: async () => { throw new ApiError(403, 'not_allowed', 'no') } })
    await expect(ask('x', places, null, null, d)).rejects.toBeInstanceOf(ApiError)
  })
})
