import { describe, expect, it } from 'vitest'
import { base64Of } from './files'

describe('base64Of', () => {
  it('encodes bytes, also past one piece', async () => {
    expect(await base64Of(new Blob([new Uint8Array([37, 80, 68, 70])]))).toBe('JVBERg==')
    const big = new Uint8Array(0x8000 * 2 + 5).fill(65)
    expect(atob(await base64Of(new Blob([big])))).toBe('A'.repeat(big.length))
  })
})
