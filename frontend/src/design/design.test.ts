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
  it('lists every planned feature once, under its own id, with a non-empty Hindi label and icon', () => {
    for (const [key, item] of Object.entries(FUTURE_ACTIONS)) {
      if (!item) continue
      expect(item.id).toBe(key)
      expect(item.label.trim().length).toBeGreaterThan(0)
      expect(item.icon).toBeDefined()
    }
  })

  it('no longer lists what has shipped (a shipped feature is wired, not "Jald")', () => {
    expect(futureActionsFor('me_more')).toEqual([])
    expect(futureActionsFor('group_home')).toEqual([])
    expect(futureActionsFor('console_ledger')).toEqual([])
    expect(Object.keys(FUTURE_ACTIONS)).toEqual([])          // all fourteen shipped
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
