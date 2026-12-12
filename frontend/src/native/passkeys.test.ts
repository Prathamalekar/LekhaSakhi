import { describe, expect, it } from 'vitest'
import { refusal } from './passkeys'

describe('refusal', () => {
  it('reads the plugin reject code', () => {
    expect(refusal({ code: 'already_here' })).toBe('already_here')
    expect(refusal({ code: 'not_here' })).toBe('not_here')
  })
  it('is null for any other failure', () => {
    expect(refusal({ code: 'passkey_failed' })).toBeNull()
    expect(refusal(new Error('x'))).toBeNull()
    expect(refusal(null)).toBeNull()
  })
})
