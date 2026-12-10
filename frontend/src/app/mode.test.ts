import { describe, expect, it } from 'vitest'
import type { Me } from '../store/types'
import { modeFor, navFor } from './mode'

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

  it('a browser is the console, signed in or not', () => {
    expect(modeFor({ native: false, bound: false, me: person(null) })).toBe('console')
    expect(modeFor({ native: false, bound: false, me: null })).toBe('console')
  })

  it('the group phone has no console screens', () => {
    expect(navFor('meeting')).toEqual(['home', 'settings'])
    expect(navFor('console')).toEqual(['home', 'members', 'ledger', 'settings'])
  })
})
