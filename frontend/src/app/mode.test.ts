import { describe, expect, it } from 'vitest'
import type { Me } from '../store/types'
import { keepsMeetingLog, managesGroup, modeFor, navFor, runsMeetings } from './mode'

const person = (device: Me['device']): Me =>
  ({ person_id: 'P1', name: 'Sunita', group_id: 'G1', member_id: 'S1', roles: [], admin: false, device })

describe('the mode switch', () => {
  it('a phone not yet bound asks for its enrolment code', () => {
    expect(modeFor({ native: true, bound: false, me: null })).toBe('enrol')
  })

  it('a bound phone that could not sign in says so', () => {
    expect(modeFor({ native: true, bound: true, me: null })).toBe('sign_in')
  })

  it('the group phone runs the meeting; her own phone shows her space', () => {
    expect(modeFor({ native: true, bound: true, me: person({ id: 'D1', kind: 'group_phone' }) })).toBe('meeting')
    expect(modeFor({ native: true, bound: true, me: person({ id: 'D2', kind: 'personal' }) })).toBe('me')
  })

  it('a browser on the development sign-in is the console', () => {
    expect(modeFor({ native: false, bound: false, me: person(null) })).toBe('console')
  })

  it('a browser no one signed in on asks for a code; once bound it is her own space', () => {
    expect(modeFor({ native: false, bound: false, me: null })).toBe('enrol')
    expect(modeFor({ native: false, bound: true, me: null })).toBe('sign_in')
    expect(modeFor({ native: false, bound: true, me: person({ id: 'D3', kind: 'personal' }) })).toBe('me')
  })

  it('the group phone has no console screens', () => {
    expect(navFor('meeting')).toEqual(['home', 'settings'])
    expect(navFor('console')).toEqual(['home', 'members', 'ledger', 'settings'])
  })
})

describe('her own phone and the group screens', () => {
  const withRoles = (roles: string[]): Me => ({ ...person({ id: 'D1', kind: 'personal' } as Me['device']), roles })
  it('the CRP, the bookkeeper and office bearers may open them', () => {
    for (const r of ['crp', 'bookkeeper', 'president', 'secretary', 'treasurer']) expect(managesGroup(withRoles([r]))).toBe(true)
  })
  it('a member alone may not, and no one signed in may not', () => {
    expect(managesGroup(withRoles(['member']))).toBe(false)
    expect(managesGroup(null)).toBe(false)
  })
})

describe('which phones keep a meeting offline', () => {
  const on = (kind: 'personal' | 'group_phone', roles: string[]): Me =>
    ({ ...person({ id: 'D1', kind } as Me['device']), roles })
  it('the group phone, and her own phone when she may run meetings (the CRP too)', () => {
    expect(keepsMeetingLog(true, on('group_phone', []))).toBe(true)
    for (const r of ['crp', 'bookkeeper', 'president', 'secretary', 'treasurer']) {
      expect(runsMeetings(on('personal', [r]))).toBe(true)
      expect(keepsMeetingLog(true, on('personal', [r]))).toBe(true)
    }
  })
  it("not a member's own phone, not a browser, not before sign-in", () => {
    expect(keepsMeetingLog(true, on('personal', ['member']))).toBe(false)
    expect(keepsMeetingLog(false, on('personal', ['crp']))).toBe(false)
    expect(keepsMeetingLog(true, null)).toBe(false)
  })
})
