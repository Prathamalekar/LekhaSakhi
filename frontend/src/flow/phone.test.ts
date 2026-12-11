import { describe, expect, it } from 'vitest'
import { indianMobile } from './phone'

describe('indianMobile', () => {
  it('reads a number however it is written', () => {
    for (const text of ['9876543210', '+91 98765 43210', '098765-43210', '919876543210']) {
      expect(indianMobile(text)).toBe('9876543210')
    }
  })
  it('refuses what is not an Indian mobile', () => {
    for (const text of ['', '12345', '5876543210', '+1 415 555 0100', '98765432101']) {
      expect(indianMobile(text)).toBeNull()
    }
  })
})
