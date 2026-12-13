import { describe, expect, it } from 'vitest'
import { concat, fromB64url, utf8 } from '../offline/canonical'
import { browserDeviceKey, memoryShelf } from './browserDeviceKey'
import { UnknownPrefixError } from './deviceKey'

describe('the browser device key', () => {
  it('is made once and kept, so the next visit signs with the same key', async () => {
    const shelf = memoryShelf()
    const { publicKey } = await browserDeviceKey(shelf).ensure()
    expect(await shelf.load()).not.toBeNull()
    const again = browserDeviceKey(shelf)                       // a new visit, same browser
    expect((await again.ensure()).publicKey).toBe(publicKey)

    const spki = await crypto.subtle.importKey('spki', fromB64url(publicKey), { name: 'ECDSA', namedCurve: 'P-256' }, false, ['verify'])
    const data = utf8('challenge')
    const signature = fromB64url(await again.sign('lekhasakhi:device:', data))
    expect(signature).toHaveLength(64)
    expect(await crypto.subtle.verify({ name: 'ECDSA', hash: 'SHA-256' }, spki, signature,
      concat(utf8('lekhasakhi:device:'), data))).toBe(true)
  })

  it('keeps the private half unextractable', async () => {
    const shelf = memoryShelf()
    await browserDeviceKey(shelf).ensure()
    expect((await shelf.load())?.privateKey.extractable).toBe(false)
  })

  it('a forgotten key is replaced by a new one', async () => {
    const shelf = memoryShelf()
    const first = (await browserDeviceKey(shelf).ensure()).publicKey
    await shelf.remove()
    expect((await browserDeviceKey(shelf).ensure()).publicKey).not.toBe(first)
  })

  it('refuses to sign anything else', async () => {
    await expect(browserDeviceKey(memoryShelf()).sign('lekhasakhi:offline-sign:' as never, utf8('x')))
      .rejects.toBeInstanceOf(UnknownPrefixError)
  })
})
