// Data by QR where there is no network: the meeting phone hands its events to someone who can see the
// books (the admin's screen), who keeps a CSV and, once online, carries them to the server
// (POST /groups/{group_id}/sync/relay). The server checks each event against the meeting phone's own
// key and chain, so the person carrying them cannot add or change anything.
//
// 1. The admin's screen makes a one-time ECDH P-256 key pair and shows its public key as one QR.
// 2. The meeting phone scans it, makes its own one-time pair, derives an AES-GCM key (HKDF-SHA-256
//    over the shared secret, bound to both public keys) and shows the payload, encrypted, as frames.
//    Anyone who photographs the frames sees nothing; only that screen's private key opens them.
// 3. The admin's screen collects the frames, opens them, checks every event's hash and the chain.
import { b64url, canonicalJson, concat, fromB64url, utf8 } from './canonical'
import { envelopeHash } from './log'
import { CAMERA_FRAME_CHARS, QrError, toFrames } from './qrFrames'
import type { Envelope, Json, StoredEvent } from './types'

const KEY_TAG = 'ls.receive'
const DATA_TAG = 'ls.data'
const VERSION = 1
const SALT = utf8('lekhasakhi:transfer:v1')
const AAD = utf8(`${DATA_TAG}:${VERSION}`)

/** What the meeting phone sends: its events and the names they need, part `part` of `parts`. */
export interface Transfer {
  group_id: string
  device_id: string
  made_at: string
  part: number
  parts: number
  /** member id -> [Devanagari, roman], for the CSV with no network. */
  names: Record<string, [string, string]>
  events: Envelope[]
}

export interface Receiver {
  /** One QR frame with this screen's public key, for the meeting phone to scan. */
  keyFrames: string[]
  /** Opens one part's payload (the joined frames), or throws QrError. */
  open: (payload: Json) => Promise<Transfer>
}

const ECDH = { name: 'ECDH', namedCurve: 'P-256' } as const

async function aesKey(own: CryptoKey, theirs: CryptoKey, info: Uint8Array): Promise<CryptoKey> {
  const secret = await crypto.subtle.deriveBits({ name: 'ECDH', public: theirs }, own, 256)
  const base = await crypto.subtle.importKey('raw', secret, 'HKDF', false, ['deriveKey'])
  return crypto.subtle.deriveKey({ name: 'HKDF', hash: 'SHA-256', salt: SALT, info: concat(info) }, base,
    { name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt'])
}

async function squeeze(bytes: Uint8Array<ArrayBuffer>, stream: CompressionStream | DecompressionStream): Promise<Uint8Array<ArrayBuffer>> {
  return new Uint8Array(await new Response(new Blob([bytes]).stream().pipeThrough(stream)).arrayBuffer())
}

const bad = (why: string) => new QrError('transfer_bad', why)

/** Step 1, on the admin's screen. The private key never leaves this page's memory. */
export async function makeReceiver(): Promise<Receiver> {
  const pair = await crypto.subtle.generateKey(ECDH, false, ['deriveBits'])
  const own = new Uint8Array(await crypto.subtle.exportKey('raw', pair.publicKey))
  const keyFrames = await toFrames({ t: KEY_TAG, v: VERSION, key: b64url(own) })
  async function open(payload: Json): Promise<Transfer> {
    if (payload.t !== DATA_TAG || payload.v !== VERSION) throw bad('not a data QR')
    let text: string
    try {
      const epk = fromB64url(String(payload.epk))
      const theirs = await crypto.subtle.importKey('raw', epk, ECDH, false, [])
      const key = await aesKey(pair.privateKey, theirs, concat(epk, own))
      const plain = await crypto.subtle.decrypt({ name: 'AES-GCM', iv: fromB64url(String(payload.iv)), additionalData: AAD },
        key, fromB64url(String(payload.ct)))
      text = new TextDecoder('utf-8', { fatal: true }).decode(await squeeze(new Uint8Array(plain), new DecompressionStream('deflate-raw')))
    } catch {
      throw bad('made for another screen, or changed on the way')
    }
    return asTransfer(JSON.parse(text))
  }
  return { keyFrames, open }
}

/** The admin's public key from her screen's QR (the joined frames' payload). */
export function receiverKey(payload: Json): string {
  if (payload.t !== KEY_TAG || payload.v !== VERSION || typeof payload.key !== 'string') {
    throw new QrError('not_a_receiver', 'not a receive QR')
  }
  return payload.key
}

/** Step 2, on the meeting phone: one part, encrypted for that screen, as QR frames. */
export async function sealFor(key: string, transfer: Transfer): Promise<string[]> {
  const theirsRaw = fromB64url(key)
  const theirs = await crypto.subtle.importKey('raw', theirsRaw, ECDH, false, [])
  const pair = await crypto.subtle.generateKey(ECDH, false, ['deriveBits'])
  const epk = new Uint8Array(await crypto.subtle.exportKey('raw', pair.publicKey))
  const aes = await aesKey(pair.privateKey, theirs, concat(epk, theirsRaw))
  const iv = crypto.getRandomValues(new Uint8Array(12))
  const packed = await squeeze(utf8(canonicalJson(transfer)), new CompressionStream('deflate-raw'))
  const ct = new Uint8Array(await crypto.subtle.encrypt({ name: 'AES-GCM', iv, additionalData: AAD }, aes, packed))
  return toFrames({ t: DATA_TAG, v: VERSION, epk: b64url(epk), iv: b64url(iv), ct: b64url(ct) }, CAMERA_FRAME_CHARS)
}

/** Which of the phone's events to send: every event of a meeting the server has not fully
 * answered, and any other event still waiting. Ones the server already has come back as
 * duplicates, and they let the CSV show the whole meeting. With nothing waiting, the last meeting,
 * so an admin with no network still gets its CSV. */
export function eventsToSend(all: StoredEvent[]): Envelope[] {
  const open = new Set(all.filter((e) => e.status === 'waiting' && e.meeting_id).map((e) => e.meeting_id))
  let picked = all.filter((e) => e.status === 'waiting' || (e.meeting_id !== null && open.has(e.meeting_id)))
  if (picked.length === 0) {
    const last = [...all].sort((a, b) => b.seq - a.seq).find((e) => e.meeting_id)?.meeting_id
    picked = last ? all.filter((e) => e.meeting_id === last) : []
  }
  return picked
    .sort((a, b) => a.seq - b.seq)
    .map((e) => ({ id: e.id, device_id: e.device_id, seq: e.seq, prev_hash: e.prev_hash, type: e.type,
      group_id: e.group_id, meeting_id: e.meeting_id, at: e.at, body: e.body, hash: e.hash, signature: e.signature }))
}

/** The events in parts small enough for QR frames (at most 99 each); every part repeats the names. */
export async function partsFor(key: string, base: Omit<Transfer, 'part' | 'parts' | 'events'>, events: Envelope[]): Promise<string[][]> {
  let size = Math.max(1, events.length)
  for (;;) {
    const chunks: Envelope[][] = []
    for (let i = 0; i < events.length; i += size) chunks.push(events.slice(i, i + size))
    if (chunks.length === 0) chunks.push([])
    try {
      const out: string[][] = []
      for (const [i, chunk] of chunks.entries()) {
        out.push(await sealFor(key, { ...base, part: i + 1, parts: chunks.length, events: chunk }))
      }
      return out
    } catch (err) {
      if (!(err instanceof QrError) || err.code !== 'qr_too_big' || size === 1) throw err
      size = Math.ceil(size / 2)
    }
  }
}

function asTransfer(value: unknown): Transfer {
  const t = value as Partial<Transfer> | null
  if (!t || typeof t.group_id !== 'string' || typeof t.device_id !== 'string' || !Array.isArray(t.events)
      || typeof t.part !== 'number' || typeof t.parts !== 'number' || !t.names || typeof t.names !== 'object') {
    throw bad('not a transfer')
  }
  return t as Transfer
}

/** What the admin's screen can check with no network: every event's hash, one phone and group,
 * and that each follows the one before it. The signatures are the server's to check (it knows the
 * phone's key), which it does when she carries them. */
export async function check(t: Transfer): Promise<string[]> {
  const problems: string[] = []
  let prev: Envelope | null = null
  for (const e of t.events) {
    const signed = { id: e.id, device_id: e.device_id, seq: e.seq, prev_hash: e.prev_hash, type: e.type,
      group_id: e.group_id, meeting_id: e.meeting_id, at: e.at, body: e.body }
    if (await envelopeHash(signed) !== e.hash) problems.push(`${e.seq}: hash`)
    if (e.device_id !== t.device_id || e.group_id !== t.group_id) problems.push(`${e.seq}: phone or group`)
    if (prev && e.seq === prev.seq + 1 && e.prev_hash !== prev.hash) problems.push(`${e.seq}: chain`)
    if (prev && e.seq <= prev.seq) problems.push(`${e.seq}: order`)
    prev = e
  }
  return problems
}

/** Parts from one phone, joined in seq order without repeats. */
export function joinParts(parts: Transfer[]): Transfer | null {
  if (parts.length === 0) return null
  const seen = new Map<string, Envelope>()
  for (const p of parts) for (const e of p.events) seen.set(e.id, e)
  const first = parts[0]
  return { ...first, part: 1, parts: 1, names: Object.assign({}, ...parts.map((p) => p.names)),
    events: [...seen.values()].sort((a, b) => a.seq - b.seq) }
}
