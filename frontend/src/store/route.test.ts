import { describe, expect, it, vi } from 'vitest'
import { ApiError } from '../api/errors'
import type { Place } from '../flow/route'
import { decide, type Deciders } from './route'
import type { IntentModel } from './intentModel'

const ALL: Place[] = ['khata', 'loan', 'loan_request', 'approvals', 'help']
const model: IntentModel = { embed: async () => new Float32Array([1, 0]), examples: [{ place: 'approvals', vector: [1, 0] }], warmMs: 1 }

function deciders(over: Partial<Deciders> = {}): Deciders {
  return { server: vi.fn(async () => null), model: () => null, online: () => true, ...over }
}

describe('her voice home decides where to go', () => {
  it('online, Gemini on the server decides; the amount is our own parser\'s', async () => {
    const d = deciders({ server: vi.fn(async () => 'loan_request' as Place) })
    expect(await decide('मुझे पाँच हज़ार का लोन चाहिए', ALL, d)).toEqual({ place: 'loan_request', by: 'gemini', amount: 5000, online: true })
    expect(d.server).toHaveBeenCalledWith('मुझे पाँच हज़ार का लोन चाहिए', ALL)
  })

  it('a place she may not use from the server is not taken', async () => {
    const d = deciders({ server: async () => 'group' as Place })
    expect((await decide('मीटिंग शुरू करो', ALL, d)).by).not.toBe('gemini')
  })

  it('with no server the phone decides: keywords, then its own model', async () => {
    const away = deciders({ server: async () => { throw new ApiError(0, 'offline', 'no network') }, model: () => Promise.resolve(model) })
    expect(await decide('मेरा लोन कितना बाकी है', ALL, away)).toEqual({ place: 'loan', by: 'rules', amount: null, online: false })
    expect(await decide('कुछ और बात', ALL, away)).toEqual({ place: 'approvals', by: 'model', amount: null, online: false })
  })

  it('offline it does not ask the server at all', async () => {
    const d = deciders({ online: () => false })
    expect((await decide('पासबुक', [...ALL, 'passbook'], d)).place).toBe('passbook')
    expect(d.server).not.toHaveBeenCalled()
  })

  it('no key on the server, no model on the phone, no keyword: not understood', async () => {
    expect(await decide('कुछ और बात', ALL, deciders())).toEqual({ place: null, by: null, amount: null, online: true })
    expect((await decide('   ', ALL, deciders())).place).toBeNull()
  })

  it('a model that fails to load leaves the keyword rules', async () => {
    const d = deciders({ model: () => Promise.reject(new Error('gone')) })
    expect((await decide('मदद चाहिए', ALL, d)).place).toBe('help')
  })
})
