// What a QR carries between two phones with no network (section 6, qr.show and qr.scan): one JSON
// payload, as canonical JSON, compressed (deflate), base64url, split into numbered frames.
//
//   LS1:<n>/<total>:<crc32 of the compressed bytes, 8 hex>:<part of the base64url>
//
// A small payload is one frame; a larger one is shown frame after frame, and the scanner keeps
// reading until it has them all. The CRC is checked once the frames are joined, so a frame from
// another payload, or a misread one, never makes a wrong answer: it makes no answer.
import { b64url, canonicalJson, fromB64url, utf8 } from './canonical'
import type { Json } from './types'

export const FRAME_VERSION = 'LS1'
/** Characters of data in one frame: about a version 15 QR, which a cheap phone's camera reads easily. */
export const FRAME_CHARS = 600
/** Frames a laptop's webcam reads off a phone (QR se data): smaller, so each square is bigger.
 *  With error correction L that is a version 9 QR (53 squares a side) instead of 93. */
export const CAMERA_FRAME_CHARS = 200

export class QrError extends Error {
  code: string
  constructor(code: string, message: string) {
    super(message)
    this.code = code
  }
}

const TABLE = (() => {
  const t = new Uint32Array(256)
  for (let n = 0; n < 256; n++) {
    let c = n
    for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1
    t[n] = c >>> 0
  }
  return t
})()

/** CRC-32 (the zip one), as 8 hex characters. */
export function crc32(bytes: Uint8Array): string {
  let c = 0xffffffff
  for (const b of bytes) c = TABLE[(c ^ b) & 0xff] ^ (c >>> 8)
  return ((c ^ 0xffffffff) >>> 0).toString(16).padStart(8, '0')
}

async function through(bytes: Uint8Array<ArrayBuffer>, stream: CompressionStream | DecompressionStream): Promise<Uint8Array<ArrayBuffer>> {
  const out = new Response(new Blob([bytes]).stream().pipeThrough(stream))
  return new Uint8Array(await out.arrayBuffer())
}

/** The payload's frames, in order. */
export async function toFrames(payload: Json, maxChars = FRAME_CHARS): Promise<string[]> {
  const packed = await through(utf8(canonicalJson(payload)), new CompressionStream('deflate-raw'))
  const data = b64url(packed)
  const crc = crc32(packed)
  const parts: string[] = []
  for (let i = 0; i < data.length; i += maxChars) parts.push(data.slice(i, i + maxChars))
  if (parts.length === 0) parts.push('')
  if (parts.length > 99) throw new QrError('qr_too_big', 'too much for QR frames')
  return parts.map((part, i) => `${FRAME_VERSION}:${i + 1}/${parts.length}:${crc}:${part}`)
}

export interface Frame {
  index: number
  total: number
  crc: string
  data: string
}

const FRAME = /^LS1:(\d{1,2})\/(\d{1,2}):([0-9a-f]{8}):([A-Za-z0-9_-]*)$/

/** One scanned text as a frame, or null when it is not one of ours. */
export function readFrame(text: string): Frame | null {
  const m = FRAME.exec(text.trim())
  if (!m) return null
  const index = Number(m[1]), total = Number(m[2])
  if (index < 1 || total < 1 || index > total) return null
  return { index, total, crc: m[3], data: m[4] }
}

/** Frames as they are scanned, in any order, repeats and strays included. */
export class FrameSet {
  private parts = new Map<number, string>()
  private total = 0
  private crc = ''

  /** 'new' (kept), 'repeat' (had it), 'other' (not ours, or another payload's: a new payload starts over). */
  add(text: string): 'new' | 'repeat' | 'other' {
    const f = readFrame(text)
    if (!f) return 'other'
    if (f.crc !== this.crc) {                 // the first frame, or another payload: start over
      this.parts.clear()
      this.crc = f.crc
      this.total = f.total
    }
    if (f.total !== this.total) return 'other'
    if (this.parts.has(f.index)) return 'repeat'
    this.parts.set(f.index, f.data)
    return 'new'
  }

  get have(): number { return this.parts.size }
  get need(): number { return this.total }
  get complete(): boolean { return this.total > 0 && this.parts.size === this.total }

  /** The payload, once every frame is in and the CRC matches. */
  async payload(): Promise<Json> {
    if (!this.complete) throw new QrError('qr_incomplete', `have ${this.have} of ${this.need} frames`)
    const data = Array.from({ length: this.total }, (_, i) => this.parts.get(i + 1)).join('')
    let packed: Uint8Array<ArrayBuffer>
    try {
      packed = fromB64url(data)
    } catch {
      throw new QrError('qr_bad', 'not base64url')
    }
    if (crc32(packed) !== this.crc) throw new QrError('qr_bad', 'the frames do not check out')
    try {
      const text = new TextDecoder('utf-8', { fatal: true }).decode(await through(packed, new DecompressionStream('deflate-raw')))
      const value: unknown = JSON.parse(text)
      if (!value || typeof value !== 'object' || Array.isArray(value)) throw new Error('not an object')
      return value as Json
    } catch {
      throw new QrError('qr_bad', 'the payload does not read')
    }
  }
}

/** All the frames at once (a test, or a scanner that returned every frame). */
export async function fromFrames(frames: string[]): Promise<Json> {
  const set = new FrameSet()
  for (const f of frames) set.add(f)
  return set.payload()
}
