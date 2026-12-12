// The bytes the phone and the server both hash and sign (backend/app/core/hashing.py):
// keys sorted, UTF-8 with no \u escapes beyond JSON's own, no spaces, and no floats (two
// languages can print the same float differently; money is whole rupees, confidence is thousandths).
// fixtures/canonical.json holds cases both sides must agree on (a test on each side reads it).

export type JsonValue = null | boolean | number | string | JsonValue[] | { [key: string]: JsonValue }

function check(value: unknown, path: string): void {
  if (value === null || typeof value === 'string' || typeof value === 'boolean') return
  if (typeof value === 'number') {
    if (!Number.isSafeInteger(value)) throw new TypeError(`only whole numbers can be hashed (${path} = ${value})`)
    return
  }
  if (Array.isArray(value)) {
    value.forEach((item, i) => check(item, `${path}[${i}]`))
    return
  }
  if (typeof value === 'object' && Object.getPrototypeOf(value) === Object.prototype) {
    for (const [key, item] of Object.entries(value as object)) check(item, `${path}.${key}`)
    return
  }
  throw new TypeError(`cannot hash ${typeof value} at ${path}`)
}

/** Plain UTF-16 order, as JavaScript's default sort (never the locale's, which would change the hash). */
const byCodeUnit = (a: string, b: string): number => (a < b ? -1 : Number(a > b))

function write(value: JsonValue): string {
  if (Array.isArray(value)) return `[${value.map(write).join(',')}]`
  if (value !== null && typeof value === 'object') {
    // Python sorts keys by code point; for the keys we use (ASCII) that is the UTF-16 order below.
    const keys = Object.keys(value).sort(byCodeUnit)
    return `{${keys.map((k) => `${JSON.stringify(k)}:${write(value[k])}`).join(',')}}`
  }
  return JSON.stringify(value)
}

/** The canonical text of a JSON value. Throws on a float or anything that is not JSON. */
export function canonicalJson(value: unknown): string {
  check(value, '$')
  return write(value as JsonValue)
}

export function utf8(text: string): Uint8Array<ArrayBuffer> {
  return new TextEncoder().encode(text) as Uint8Array<ArrayBuffer>
}

export function hex(bytes: Uint8Array): string {
  return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('')
}

export function fromHex(text: string): Uint8Array<ArrayBuffer> {
  const out = new Uint8Array(text.length / 2)
  for (let i = 0; i < out.length; i++) out[i] = Number.parseInt(text.slice(i * 2, i * 2 + 2), 16)
  return out
}

export async function sha256(data: Uint8Array<ArrayBuffer> | string): Promise<Uint8Array<ArrayBuffer>> {
  const bytes = typeof data === 'string' ? utf8(data) : data
  return new Uint8Array(await crypto.subtle.digest('SHA-256', bytes))
}

/** SHA-256 as 64 lower-case hex characters, as the server's sha256_hex. */
export async function sha256Hex(data: Uint8Array<ArrayBuffer> | string): Promise<string> {
  return hex(await sha256(data))
}

export function concat(...parts: Uint8Array[]): Uint8Array<ArrayBuffer> {
  const out = new Uint8Array(parts.reduce((n, p) => n + p.length, 0))
  let at = 0
  for (const p of parts) { out.set(p, at); at += p.length }
  return out
}

/** Bytes to base64url without padding, as WebAuthn JSON and the signed events use. */
export function b64url(data: ArrayBuffer | Uint8Array): string {
  const bytes = data instanceof Uint8Array ? data : new Uint8Array(data)
  let text = ''
  for (const b of bytes) text += String.fromCodePoint(b)
  const padded = btoa(text)
  const end = padded.indexOf('=')            // base64 pads only at the end
  return (end === -1 ? padded : padded.slice(0, end)).replaceAll('+', '-').replaceAll('/', '_')
}

export function fromB64url(text: string): Uint8Array<ArrayBuffer> {
  const plain = text.replaceAll('-', '+').replaceAll('_', '/')
  const raw = atob(plain + '='.repeat((4 - (plain.length % 4)) % 4))
  const out = new Uint8Array(raw.length)
  for (let i = 0; i < raw.length; i++) out[i] = raw.codePointAt(i) ?? 0
  return out
}

/** Money is whole rupees: a non-negative safe integer. */
export function isWholeRupees(value: unknown): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value) && value >= 0
}
