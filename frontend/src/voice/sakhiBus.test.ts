import { describe, expect, it } from 'vitest'
import { askSakhi, closeSakhi, openPlace, sakhiState, takeOpening, type Opening } from './sakhiBus'

describe('the Sakhi bus', () => {
  it('opens a place only in the app that knows it, and only once', () => {
    openPlace('goals', 5000)
    const seen: Opening[] = []
    takeOpening(['members', 'ledger'], sakhiState().opening, (o) => seen.push(o))
    expect(seen).toEqual([])                                   // not this app's: left for the other
    expect(sakhiState().opening?.place).toBe('goals')
    takeOpening(['goals'], sakhiState().opening, (o) => seen.push(o))
    expect(seen.map((o) => [o.place, o.amount])).toEqual([['goals', 5000]])
    expect(sakhiState().opening).toBeNull()                    // taken: a re-render opens nothing
  })

  it('asking for the same place again opens it again', () => {
    openPlace('khata')
    const first = sakhiState().opening!.n
    takeOpening(['khata'], sakhiState().opening, () => {})
    openPlace('khata')
    expect(sakhiState().opening!.n).toBeGreaterThan(first)
  })

  it('a screen mic opens Sakhi listening; closing it stops listening', () => {
    askSakhi(true)
    expect(sakhiState().sheet).toMatchObject({ open: true, listen: true })
    closeSakhi()
    expect(sakhiState().sheet).toMatchObject({ open: false, listen: false })
  })
})
