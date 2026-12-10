import { describe, expect, it } from 'vitest'
import { asker, askerStep, signer, signerStep } from './offlineApproval'

describe('the group phone asking by QR', () => {
  it('shows, scans, checks, and is done at the third yes; a repeat or a no does not count', () => {
    let s = asker(3, ['A'])
    expect(s.phase).toBe('showing')
    const answer = (personId: string, decision: 'approve' | 'reject' = 'approve') => {
      s = askerStep(s, { type: 'SCAN' })
      expect(s.effect).toBe('scan')
      s = askerStep(s, { type: 'SCANNED', frames: ['f'] })
      expect(s).toMatchObject({ phase: 'checking', effect: 'check', scanned: ['f'] })
      s = askerStep(s, { type: 'CHECKED', personId, decision })
    }
    answer('A')
    expect(s).toMatchObject({ phase: 'showing', note: 'already', approved: ['A'] })
    answer('B', 'reject')
    expect(s).toMatchObject({ phase: 'showing', rejected: ['B'] })
    answer('C')
    expect(s.phase).toBe('showing')
    answer('D')
    expect(s).toMatchObject({ phase: 'done', approved: ['A', 'C', 'D'] })
    expect(asker(3, ['A', 'B', 'C']).phase).toBe('done')
  })

  it('picks up the answers already in the log', () => {
    const s = askerStep(asker(3), { type: 'LOADED', approved: ['A', 'B'], rejected: ['C'] })
    expect(s).toMatchObject({ phase: 'showing', approved: ['A', 'B'], rejected: ['C'] })
    expect(askerStep(asker(3), { type: 'LOADED', approved: ['A', 'B', 'D'], rejected: [] }).phase).toBe('done')
  })

  it('a refused answer goes back to showing with its note; a cancelled scan too', () => {
    let s = askerStep(asker(3), { type: 'SCAN' })
    s = askerStep(s, { type: 'CANCELLED' })
    expect(s.phase).toBe('showing')
    s = askerStep(askerStep(s, { type: 'SCAN' }), { type: 'SCANNED', frames: ['x'] })
    s = askerStep(s, { type: 'REFUSED', note: 'Yeh jawab kisi aur QR ka hai.' })
    expect(s).toMatchObject({ phase: 'showing', note: 'Yeh jawab kisi aur QR ka hai.', scanned: null })
  })
})

describe('her phone answering by QR', () => {
  const line = { speak: 'बैठक', show: 'Baithak' }

  it('scan, hear, yes, fingerprint, answer', () => {
    let s = signer()
    expect(s.effect).toBe('scan')
    expect(signerStep(s, { type: 'YES' })).toBe(s)                 // no yes before she has heard it
    s = signerStep(s, { type: 'SCANNED', frames: ['a'], line })
    expect(s).toMatchObject({ phase: 'reading', effect: 'speak' })
    expect(signerStep(s, { type: 'YES' })).toBe(s)
    s = signerStep(s, { type: 'SPOKEN' })
    s = signerStep(s, { type: 'YES' })
    expect(s).toMatchObject({ phase: 'signing', decision: 'approve', effect: 'sign' })
    s = signerStep(s, { type: 'SIGNED', frames: ['ans'] })
    expect(s).toMatchObject({ phase: 'answering', answer: ['ans'] })
  })

  it('a no needs its reason; a cancelled fingerprint goes back to deciding', () => {
    let s = signerStep(signerStep(signer(), { type: 'SCANNED', frames: ['a'], line }), { type: 'SPOKEN' })
    expect(signerStep(s, { type: 'NO', reason: '  ' })).toMatchObject({ phase: 'deciding', note: 'reason_needed' })
    s = signerStep(s, { type: 'NO', reason: 'Rakam galat hai' })
    expect(s).toMatchObject({ phase: 'signing', decision: 'reject', reason: 'Rakam galat hai' })
    expect(signerStep(s, { type: 'CANCELLED' }).phase).toBe('deciding')
    expect(signerStep(s, { type: 'FAILED', note: 'x' })).toMatchObject({ phase: 'failed', note: 'x' })
    expect(signerStep(s, { type: 'AGAIN' }).phase).toBe('scanning')
  })
})
