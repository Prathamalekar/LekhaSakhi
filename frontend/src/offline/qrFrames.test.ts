// QR frames: any payload survives the trip, in any order, and nothing wrong ever reads as right.
// The drawn QR is read back by an independent decoder (jsQR, a test-only dependency).
import jsQR from 'jsqr'
import { describe, expect, it } from 'vitest'
import { qrMatrix } from '../native/qr'
import { crc32, FRAME_CHARS, FrameSet, fromFrames, readFrame, toFrames } from './qrFrames'
import { utf8 } from './canonical'

const ask = { v: 1, kind: 'offline_sign_ask', subject_event_id: '01JE0000000000000000000000', subject_hash: 'ab'.repeat(32),
  nonce: 'AAAAAAAAAAAAAAAAAAAAAA', issued_at: '2026-12-11T10:00:00+05:30', group_id: 'G',
  speak: 'ग्यारह दिसंबर की बैठक नंबर एक शुरू करें।', show: '11 Dec ki baithak number 1 shuru karein.' }

/** Random-looking text that does not compress: many frames. */
function big(n: number): Record<string, string> {
  let x = 12345
  const out: Record<string, string> = {}
  for (let i = 0; i < n; i++) {
    x = (x * 1103515245 + 12345) % 2147483648
    out[`k${i}`] = x.toString(36) + (x * 7).toString(36)
  }
  return out
}

function draw(text: string, scale = 4, margin = 4): { data: Uint8ClampedArray; size: number } {
  const m = qrMatrix(text)
  const size = (m.length + margin * 2) * scale
  const data = new Uint8ClampedArray(size * size * 4).fill(255)
  m.forEach((row, r) => row.forEach((dark, c) => {
    if (!dark) return
    for (let y = 0; y < scale; y++) for (let x = 0; x < scale; x++) {
      const i = (((r + margin) * scale + y) * size + (c + margin) * scale + x) * 4
      data[i] = data[i + 1] = data[i + 2] = 0
    }
  }))
  return { data, size }
}

describe('QR frames', () => {
  it('a small payload is one frame, and comes back exactly', async () => {
    const frames = await toFrames(ask)
    expect(frames).toHaveLength(1)
    expect(frames[0]).toMatch(/^LS1:1\/1:[0-9a-f]{8}:[A-Za-z0-9_-]+$/)
    expect(await fromFrames(frames)).toEqual(ask)
  })

  it('a large one is many frames, read in any order, with repeats and strays', async () => {
    const payload = big(400)
    const frames = await toFrames(payload)
    expect(frames.length).toBeGreaterThan(3)
    expect(frames.every((f) => f.length <= FRAME_CHARS + 20)).toBe(true)
    const set = new FrameSet()
    expect(set.add('https://example.com')).toBe('other')
    for (const f of [...frames].reverse()) expect(set.add(f)).toBe('new')
    expect(set.add(frames[0])).toBe('repeat')
    expect(set.complete).toBe(true)
    expect(await set.payload()).toEqual(payload)
  })

  it('a frame of another payload starts over; a misread frame gives no answer, never a wrong one', async () => {
    const one = await toFrames(big(300)), two = await toFrames(ask)
    const set = new FrameSet()
    set.add(one[0])
    set.add(two[0])
    expect(set.complete).toBe(true)
    expect(await set.payload()).toEqual(ask)

    const bad = [...one]
    const f = readFrame(bad[1])!
    const flipped = f.data.slice(0, 10) + (f.data[10] === 'A' ? 'B' : 'A') + f.data.slice(11)
    bad[1] = `LS1:${f.index}/${f.total}:${f.crc}:${flipped}`
    await expect(fromFrames(bad)).rejects.toMatchObject({ code: 'qr_bad' })
    await expect(fromFrames(one.slice(1))).rejects.toMatchObject({ code: 'qr_incomplete' })
  })

  it('crc32 is the zip one', () => {
    expect(crc32(utf8('123456789'))).toBe('cbf43926')
  })

  it('each drawn frame reads back with an independent decoder', async () => {
    for (const frame of [...await toFrames(ask), ...(await toFrames(big(200))).slice(0, 2)]) {
      const { data, size } = draw(frame)
      expect(jsQR(data, size, size)?.data).toBe(frame)
    }
  })
})
