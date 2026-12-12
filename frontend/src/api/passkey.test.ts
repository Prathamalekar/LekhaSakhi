import { describe, expect, it } from 'vitest'
import { creationOptions, credentialJson, fromB64url, requestOptions, toB64url } from './passkey'

const bytes = (...b: number[]) => new Uint8Array(b)

describe('base64url', () => {
  it('round-trips any bytes without padding', () => {
    for (const data of [bytes(), bytes(0), bytes(251, 255), bytes(1, 2, 3, 4, 5), new Uint8Array(48).map((_, i) => i * 7)]) {
      const text = toB64url(data)
      expect(text).not.toMatch(/[+/=]/)
      expect([...fromB64url(text)]).toEqual([...data])
    }
  })
  it('reads the server\'s encoding', () => {
    expect(toB64url(bytes(0xfb, 0xff))).toBe('-_8')
    expect([...fromB64url('-_8')]).toEqual([0xfb, 0xff])
  })
})

describe('options from the server', () => {
  it('turns registration options into bytes where WebAuthn wants bytes', () => {
    const o = creationOptions({
      rp: { id: 'localhost', name: 'Lekha Sakhi' }, user: { id: 'AQID', name: 'Sunita', displayName: 'Sunita' },
      challenge: 'BAUG', pubKeyCredParams: [{ type: 'public-key', alg: -7 }], excludeCredentials: [{ id: 'Bw', type: 'public-key' }],
    })
    expect([...(o.user.id as Uint8Array)]).toEqual([1, 2, 3])
    expect([...(o.challenge as Uint8Array)]).toEqual([4, 5, 6])
    expect([...(o.excludeCredentials![0].id as Uint8Array)]).toEqual([7])
    expect(o.rp.name).toBe('Lekha Sakhi')
  })
  it('limits signing to her own passkeys', () => {
    const o = requestOptions({ challenge: 'AA', rpId: 'localhost', allowCredentials: [{ id: 'CQ', type: 'public-key', transports: ['internal'] }], userVerification: 'required' })
    expect(o.allowCredentials!.map((c) => [...(c.id as Uint8Array)])).toEqual([[9]])
    expect(o.userVerification).toBe('required')
  })
})

describe('credential to JSON', () => {
  const buf = (...b: number[]) => bytes(...b).buffer
  it('sends a registration the way the server parses it', () => {
    const json = credentialJson({ id: 'AQ', rawId: buf(1), type: 'public-key', authenticatorAttachment: 'platform',
      response: { clientDataJSON: buf(2), attestationObject: buf(3), getTransports: () => ['internal'] } })
    expect(json).toEqual({ id: 'AQ', rawId: 'AQ', type: 'public-key', clientExtensionResults: {}, authenticatorAttachment: 'platform',
      response: { clientDataJSON: 'Ag', attestationObject: 'Aw', transports: ['internal'] } })
  })
  it('sends a signature with its authenticator data', () => {
    const json = credentialJson({ id: 'AQ', rawId: buf(1), type: 'public-key',
      response: { clientDataJSON: buf(2), authenticatorData: buf(4), signature: buf(5), userHandle: null } })
    expect(json.response).toEqual({ clientDataJSON: 'Ag', authenticatorData: 'BA', signature: 'BQ', userHandle: null })
  })
})
