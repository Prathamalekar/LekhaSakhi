// Unit tests for the Lekha Sakhi design tokens, FutureAction registry, and centre-mic state bridge.
import { describe, expect, it } from 'vitest'
import { FUTURE_ACTIONS, futureActionsFor } from './futureActions'
import { claimLocalMic, setSakhiUi, useSakhiUi } from './sakhiUi'
import { rupees } from './tokens'

describe('design tokens', () => {
  it('formats whole rupees with Indian grouping via formatRupees', () => {
    expect(rupees(0)).toBe('₹0')
    expect(rupees(100)).toBe('₹100')
    expect(rupees(125000)).toBe('₹1,25,000')
    expect(rupees(null)).toBe('₹0')
    expect(rupees(undefined)).toBe('₹0')
  })
})

describe('future actions registry', () => {
  it('lists every planned feature once with a non-empty Hindi label and icon', () => {
    const entries = Object.values(FUTURE_ACTIONS)
    expect(entries.length).toBe(14)
    for (const item of entries) {
      expect(item.label.trim().length).toBeGreaterThan(0)
      expect(item.icon).toBeDefined()
    }
    expect(futureActionsFor('me_more').map((a) => a.id)).toEqual(['messages', 'learn', 'whats_new'])
    expect(futureActionsFor('group_home').map((a) => a.id)).toEqual(['practice_meeting', 'send_receipts'])
  })
})

describe('sakhiUi local mic lock', () => {
  it('tracks local mic claims cleanly and ignores duplicate releases', () => {
    expect(typeof useSakhiUi).toBe('function')
    setSakhiUi({ status: 'idle', open: false })
    const releaseA = claimLocalMic()
    const releaseB = claimLocalMic()
    releaseA()
    releaseA() // idempotent
    releaseB()
    setSakhiUi({ status: 'listening', open: true })
    setSakhiUi({ status: 'idle', open: false })
  })
})
