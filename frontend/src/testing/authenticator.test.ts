import { describe, expect, it } from 'vitest'
import { hex } from '../offline/canonical'
import { cbor, derSignature } from './authenticator'

describe('the test authenticator', () => {
  it('writes CBOR as RFC 8949 does', () => {
    expect(hex(cbor({ fmt: 'none' }))).toBe('a163666d74646e6f6e65')
    expect(hex(cbor(new Map([[1, 2], [3, -7], [-1, 1]])))).toBe('a3010203262001')
    expect(hex(cbor(new Uint8Array(300)).slice(0, 3))).toBe('59012c')
  })

  it('turns r||s into DER, with a zero byte where the high bit is set', () => {
    const raw = new Uint8Array(64); raw[0] = 0x80; raw[63] = 1
    const der = derSignature(raw)
    expect(hex(der.slice(0, 6))).toBe('302602210080')   // r: 0x00, then its 32 bytes
    expect(hex(der.slice(-3))).toBe('020101')      // s: one byte, the leading zeros dropped
  })
})
