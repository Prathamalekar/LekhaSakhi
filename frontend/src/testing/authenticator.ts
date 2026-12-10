// A software passkey authenticator for tests: what an office bearer's fingerprint and keystore do.
// The same as backend/tests/authenticator.py: real WebAuthn answers (P-256 keys, "none"
// attestation, CBOR, DER signatures), so the server checks them with py_webauthn as it would a phone's.
// Only tests import this folder (src/architecture.test.ts).
import { b64url, concat, fromB64url, sha256, utf8 } from '../offline/canonical'
import type { Json } from '../offline/types'

export const ORIGIN = 'http://localhost:8080'
export const RP_ID = 'localhost'

type Cbor = number | string | Uint8Array | Cbor[] | Map<number | string, Cbor> | { [key: string]: Cbor }

function head(major: number, n: number): Uint8Array<ArrayBuffer> {
  const m = major << 5
  if (n < 24) return new Uint8Array([m | n])
  if (n < 0x100) return new Uint8Array([m | 24, n])
  if (n < 0x10000) return new Uint8Array([m | 25, n >> 8, n & 0xff])
  return new Uint8Array([m | 26, (n >>> 24) & 0xff, (n >> 16) & 0xff, (n >> 8) & 0xff, n & 0xff])
}

/** Just enough CBOR for an attestation object and a COSE key. */
export function cbor(value: Cbor): Uint8Array<ArrayBuffer> {
  if (typeof value === 'number') return value >= 0 ? head(0, value) : head(1, -1 - value)
  if (typeof value === 'string') { const b = utf8(value); return concat(head(3, b.length), b) }
  if (value instanceof Uint8Array) return concat(head(2, value.length), new Uint8Array(value))
  if (Array.isArray(value)) return concat(head(4, value.length), ...value.map(cbor))
  const entries = value instanceof Map ? [...value.entries()] : Object.entries(value)
  return concat(head(5, entries.length), ...entries.flatMap(([k, v]) => [cbor(k), cbor(v)]))
}

/** WebCrypto's r||s as the DER that WebAuthn assertions carry. */
export function derSignature(raw: Uint8Array): Uint8Array<ArrayBuffer> {
  const int = (bytes: Uint8Array) => {
    let i = 0
    while (i < bytes.length - 1 && bytes[i] === 0) i++
    const trimmed = bytes.slice(i)
    const body = trimmed[0] & 0x80 ? concat(new Uint8Array([0]), new Uint8Array(trimmed)) : new Uint8Array(trimmed)
    return concat(new Uint8Array([0x02, body.length]), body)
  }
  const seq = concat(int(raw.slice(0, 32)), int(raw.slice(32)))
  return concat(new Uint8Array([0x30, seq.length]), seq)
}

const be32 = (n: number) => new Uint8Array([(n >>> 24) & 0xff, (n >> 16) & 0xff, (n >> 8) & 0xff, n & 0xff])

interface Credential { id: Uint8Array<ArrayBuffer>; key: CryptoKeyPair; userHandle: Uint8Array<ArrayBuffer>; count: number }

interface CreateOptions { challenge: string; rp: { id?: string | null }; user: { id: string } }
interface GetOptions { challenge: string; allowCredentials?: Array<{ id: string }> | null }

/** One phone's passkeys. */
export class Authenticator {
  credentials = new Map<string, Credential>()
  origin: string
  rpId: string
  constructor(origin = ORIGIN, rpId = RP_ID) {
    this.origin = origin
    this.rpId = rpId
  }

  /** navigator.credentials.create(): a new key for this relying party and person. */
  async create(options: CreateOptions): Promise<Json> {
    const key = await crypto.subtle.generateKey({ name: 'ECDSA', namedCurve: 'P-256' }, false, ['sign'])
    const id = crypto.getRandomValues(new Uint8Array(32))
    this.credentials.set(b64url(id), { id, key, userHandle: fromB64url(options.user.id), count: 0 })
    const raw = new Uint8Array(await crypto.subtle.exportKey('raw', key.publicKey))     // 0x04 || x || y
    const cose = cbor(new Map<number, Cbor>([[1, 2], [3, -7], [-1, 1], [-2, raw.slice(1, 33)], [-3, raw.slice(33)]]))
    const authData = concat(await sha256(utf8(options.rp.id ?? this.rpId)), new Uint8Array([0x45]), be32(0),
      new Uint8Array(16), new Uint8Array([0, id.length]), id, cose)
    const client = utf8(JSON.stringify({ type: 'webauthn.create', challenge: options.challenge, origin: this.origin, crossOrigin: false }))
    return {
      id: b64url(id), rawId: b64url(id), type: 'public-key',
      response: { clientDataJSON: b64url(client), attestationObject: b64url(cbor({ fmt: 'none', attStmt: {}, authData })),
        transports: ['internal'] },
      clientExtensionResults: {}, authenticatorAttachment: 'platform',
    }
  }

  /** navigator.credentials.get(): her fingerprint signs the challenge with one of her keys. */
  async get(options: GetOptions): Promise<Json> {
    const allowed = (options.allowCredentials ?? []).map((c) => c.id)
    const chosen = allowed.find((id) => this.credentials.has(id)) ?? [...this.credentials.keys()][0]
    const cred = this.credentials.get(chosen)
    if (!cred) throw new Error('no passkey on this phone')
    cred.count += 1
    const authData = concat(await sha256(utf8(this.rpId)), new Uint8Array([0x05]), be32(cred.count))
    const client = utf8(JSON.stringify({ type: 'webauthn.get', challenge: options.challenge, origin: this.origin, crossOrigin: false }))
    const raw = new Uint8Array(await crypto.subtle.sign({ name: 'ECDSA', hash: 'SHA-256' }, cred.key.privateKey,
      concat(authData, await sha256(client))))
    return {
      id: chosen, rawId: chosen, type: 'public-key',
      response: { clientDataJSON: b64url(client), authenticatorData: b64url(authData),
        signature: b64url(derSignature(raw)), userHandle: b64url(cred.userHandle) },
      clientExtensionResults: {}, authenticatorAttachment: 'platform',
    }
  }
}
