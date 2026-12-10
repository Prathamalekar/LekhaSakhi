import { describe, expect, it } from 'vitest'
import { concat, fromB64url, utf8 } from '../offline/canonical'
import { UnknownPrefixError } from './deviceKey'
import { webDeviceKey } from './webDeviceKey'

describe('the web device key', () => {
  it('signs prefix + data, and the server can check it with the public key it was given', async () => {
    const key = await webDeviceKey()
    const { publicKey } = await key.ensure()
    expect((await key.ensure()).publicKey).toBe(publicKey)                     // made once
    const spki = await crypto.subtle.importKey('spki', fromB64url(publicKey), { name: 'ECDSA', namedCurve: 'P-256' }, false, ['verify'])
    const data = utf8('challenge')
    const signature = fromB64url(await key.sign('lekhasakhi:device:', data))
    expect(signature).toHaveLength(64)                                          // r||s
    const verify = (message: Uint8Array<ArrayBuffer>) => crypto.subtle.verify({ name: 'ECDSA', hash: 'SHA-256' }, spki, signature, message)
    expect(await verify(concat(utf8('lekhasakhi:device:'), data))).toBe(true)
    expect(await verify(concat(utf8('lekhasakhi:event:'), data))).toBe(false)
  })

  it('refuses to sign anything else', async () => {
    const key = await webDeviceKey()
    await expect(key.sign('lekhasakhi:offline-sign:' as never, utf8('x'))).rejects.toBeInstanceOf(UnknownPrefixError)
    await expect(key.sign('' as never, utf8('lekhasakhi:device:x'))).rejects.toBeInstanceOf(UnknownPrefixError)
  })
})
