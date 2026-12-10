import { describe, expect, it } from 'vitest'
import type { CashCount } from '../store/types'
import { afterCount, bump, counted, differenceOf, notesTotal } from './cashCount'

const result = (o: Partial<CashCount>): CashCount => ({
  matches: true, expected: 300, counted: 300, difference: 0, explained: false, closed: true, waiting_proposals: 0,
  recheck_member_ids: [], line: { speak: '', show: '' }, ...o,
})

describe('note counter', () => {
  it('totals notes and coins', () => {
    expect(notesTotal({})).toBe(0)
    expect(notesTotal({ 200: 1, 50: 1, 20: 2, coins: 10 })).toBe(300)
    expect(notesTotal({ 500: 3, 100: 4, 10: 5 })).toBe(1950)
  })
  it('never counts below zero notes', () => {
    expect(bump(bump({}, '100', 1), '100', -3)).toEqual({ 100: 0 })
    expect(bump({ 500: 2 }, '500', 1)).toEqual({ 500: 3 })
  })
  it('sends only the notes she counted', () => {
    expect(counted({ 500: 0, 100: 2, coins: 0 })).toEqual({ 100: 2 })
  })
  it('shows the live difference (positive = short)', () => {
    expect(differenceOf(300, 290)).toBe(10)
    expect(differenceOf(300, 320)).toBe(-20)
  })
})

describe('after the count', () => {
  it('goes to the seal once closed', () => {
    expect(afterCount(result({}))).toBe('seal')
    expect(afterCount(result({ matches: false, explained: true, difference: 10 }))).toBe('seal')
  })
  it('asks for the waiting decisions first', () => {
    expect(afterCount(result({ closed: false, waiting_proposals: 1 }))).toBe('decide')
  })
  it('asks why the cash differs', () => {
    expect(afterCount(result({ closed: false, matches: false, difference: 10 }))).toBe('reason')
  })
})
