import { describe, expect, it } from 'vitest'
import fixtures from './canonical.fixtures.json'
import { b64url, canonicalJson, fromB64url, hex, isWholeRupees, sha256Hex } from './canonical'
import { localTime, newId } from './ids'

describe('the same bytes as the server', () => {
  for (const c of fixtures.cases) {
    it(c.name, async () => {
      expect(canonicalJson(c.value)).toBe(c.canonical)
      expect(await sha256Hex(canonicalJson(c.value))).toBe(c.sha256)
    })
  }

  it('refuses floats and things that are not JSON', () => {
    expect(() => canonicalJson({ confidence: 0.87 })).toThrow('whole numbers')
    expect(() => canonicalJson({ at: new Date() })).toThrow('cannot hash')
    expect(() => canonicalJson({ n: 2 ** 60 })).toThrow()
    expect(() => canonicalJson({ u: undefined })).toThrow()
  })

  it('money is whole rupees', () => {
    expect(isWholeRupees(500)).toBe(true)
    expect([12.5, -1, '500', null, Number.NaN].some(isWholeRupees)).toBe(false)
  })

  it('base64url both ways', () => {
    const bytes = new Uint8Array([0, 250, 255, 62, 63])
    expect(fromB64url(b64url(bytes))).toEqual(bytes)
    expect(b64url(bytes)).not.toMatch(/[+/=]/)
  })
})

describe('ids and times made on the phone', () => {
  it('ULIDs are 26 characters, unique, and sort by time', () => {
    const a = newId(1_700_000_000_000)
    const b = newId(1_700_000_000_000)
    const c = newId(1_700_000_000_001)
    expect(a).toMatch(/^[0-9A-HJKMNP-TV-Z]{26}$/)
    expect(new Set([a, b, c]).size).toBe(3)
    expect([c, b, a].sort()).toEqual([a, b, c])
  })

  it('the clock carries its offset', () => {
    expect(localTime(new Date())).toMatch(/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d$/)
  })
})

describe('offline signatures', () => {
  it('the challenge is the bytes the server makes (fixture from identity.passkeys)', async () => {
    const { offlineChallenge } = await import('./offlineSign')
    for (const c of fixtures.offline_challenges) {
      expect(hex(await offlineChallenge(c.subject_hash, c.nonce, c.issued_at))).toBe(c.challenge)
    }
  })

  it('an ask has a 16-byte nonce; an answer asked over 72 hours ago is refused', async () => {
    const { addOfflineSignature, askFor } = await import('./offlineSign')
    const { memoryStorage } = await import('./storage')
    const subject = { id: '01JF0000000000000000000001', hash: 'ab'.repeat(32) } as Parameters<typeof askFor>[0]
    const ask = askFor(subject, new Date('2026-12-10T05:00:00Z'))
    expect(fromB64url(ask.nonce)).toHaveLength(16)
    const phone = { storage: memoryStorage(), deviceId: 'D', groupId: 'G', signer: { sign: async () => 'sig' } }
    const answer = { person_id: 'P', decision: 'approve' as const, credential: {} }
    await expect(addOfflineSignature(phone, ask, answer, null, Date.parse('2026-12-13T05:00:01Z')))
      .rejects.toMatchObject({ code: 'offline_sign_too_old' })
    const made = await addOfflineSignature(phone, ask, answer, null, Date.parse('2026-12-11T05:00:00Z'))
    expect(made.body).toMatchObject({ subject_event_id: subject.id, nonce: ask.nonce, issued_at: ask.issued_at, reason: '' })
  })
})
