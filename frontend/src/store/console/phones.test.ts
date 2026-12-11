import { describe, expect, it } from 'vitest'
import type { RoleRow } from '../types'
import { personOf } from './phones'
import { spaced } from '../../screens/console/Members'

const row = (person_id: string, member_id: string | null, ended_at: string | null = null): RoleRow =>
  ({ id: `R-${person_id}`, person_id, name: 'x', role: 'member', member_id, started_at: '2026-12-11T00:00:00Z', ended_at })

describe('phone codes', () => {
  it('a member who is already a person keeps that person (and her passkeys)', () => {
    expect(personOf('M1', [row('P9', 'M2'), row('P1', 'M1')])).toBe('P1')
  })
  it('an ended role does not count, and a new member has no person yet', () => {
    expect(personOf('M1', [row('P1', 'M1', '2026-12-01T00:00:00Z')])).toBeNull()
    expect(personOf('M3', [])).toBeNull()
  })
  it('the code is shown in two halves to read aloud', () => {
    expect(spaced('12345678')).toBe('1234 5678')
  })
})
