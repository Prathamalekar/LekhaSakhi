import { describe, expect, it, vi } from 'vitest'
import { createEngineListener, type RecognitionEngine } from './engineListener'

function engine(answer: RecognitionEngine['listen']) {
  return { listen: vi.fn(answer), finish: vi.fn(), stop: vi.fn() }
}

describe('the phone’s own listener', () => {
  it('gives every alternative it heard, trimmed, and the words as they come', async () => {
    const shown: string[] = []
    const e = engine(async (partial) => {
      partial('सौ')
      return { alternatives: [{ text: ' सौ बचत ', confidence: 0.9 }, { text: '', confidence: 0 }, { text: 'सो बचत', confidence: 0.4 }] }
    })
    const heard = await createEngineListener(e).listen({ timeoutMs: 5000, onInterim: (t) => shown.push(t) })
    expect(heard).toEqual({ kind: 'heard', alternatives: [{ text: 'सौ बचत', confidence: 0.9 }, { text: 'सो बचत', confidence: 0.4 }] })
    expect(shown).toEqual(['सौ'])
  })

  it('silence and our own stop are not errors; the words shown so far still count', async () => {
    expect(await createEngineListener(engine(async () => ({ alternatives: [], error: 'silence' }))).listen({ timeoutMs: 5000 }))
      .toEqual({ kind: 'silence' })
    expect(await createEngineListener(engine(async (p) => { p('दो सौ'); return { alternatives: [], error: 'aborted' } })).listen({ timeoutMs: 5000 }))
      .toEqual({ kind: 'heard', alternatives: [{ text: 'दो सौ', confidence: 0 }] })
  })

  it('a real failure says which (no Hindi pack, no network)', async () => {
    expect(await createEngineListener(engine(async () => ({ alternatives: [], error: 'language-unavailable' }))).listen({ timeoutMs: 5000 }))
      .toEqual({ kind: 'error', error: 'language-unavailable' })
  })

  it('at the time limit it asks for the result, then stops and keeps what was shown', async () => {
    vi.useFakeTimers()
    const e = engine((partial) => { partial('पचास'); return new Promise(() => undefined) })
    const heard = createEngineListener(e).listen({ timeoutMs: 1000 })
    await vi.advanceTimersByTimeAsync(1000)
    expect(e.finish).toHaveBeenCalledOnce()
    await vi.advanceTimersByTimeAsync(2500)
    expect(e.stop).toHaveBeenCalledOnce()
    expect(await heard).toEqual({ kind: 'heard', alternatives: [{ text: 'पचास', confidence: 0 }] })
    vi.useRealTimers()
  })
})
