// A device key made with the browser's WebCrypto: P-256, the private key not extractable. Used in
// tests, and wherever the Android Keystore key (A4's DeviceKey plugin) is not there. The server
// takes its public key as SubjectPublicKeyInfo (DER, base64url) and its r||s signatures.
import { b64url, concat, utf8 } from '../offline/canonical'
import { checkPrefix, type DeviceKey } from './deviceKey'

export async function webDeviceKey(): Promise<DeviceKey> {
  const pair = await crypto.subtle.generateKey({ name: 'ECDSA', namedCurve: 'P-256' }, false, ['sign', 'verify'])
  const publicKey = b64url(new Uint8Array(await crypto.subtle.exportKey('spki', pair.publicKey)))
  return {
    ensure: async () => ({ publicKey }),
    sign: async (prefix, data) => {
      checkPrefix(prefix)
      return b64url(new Uint8Array(
        await crypto.subtle.sign({ name: 'ECDSA', hash: 'SHA-256' }, pair.privateKey, concat(utf8(prefix), data))))
    },
  }
}
