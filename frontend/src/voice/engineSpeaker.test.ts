import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createEngineSpeaker, type EngineVoice, type SpeechEngine } from './engineSpeaker'

vi.mock('./chime', () => ({ chime: vi.fn() }))

function engine(voices: EngineVoice[]): SpeechEngine & { said: Array<[string, string, number]> } {
  const said: Array<[string, string, number]> = []
  return {
    said,
    voices: async () => voices,
    speak: async (text, voice, rate) => { said.push([text, voice, rate]) },
    stop: () => undefined,
  }
}

const LINE = { speak: 'पाँच सौ रुपये', show: '₹500' }

beforeEach(() => {
  const kept = new Map<string, string>()
  vi.stubGlobal('localStorage', {
    getItem: (k: string) => kept.get(k) ?? null, setItem: (k: string, v: string) => { kept.set(k, v) },
    removeItem: (k: string) => { kept.delete(k) },
  })
})
afterEach(() => { vi.unstubAllGlobals(); vi.useRealTimers() })

describe('the phone\'s own speech engine', () => {
  it('speaks with the best Hindi voice (India first, then quality), or the one she chose', async () => {
    const e = engine([{ id: 'hi-x-low', lang: 'hi-IN', quality: 200 }, { id: 'hi-other', lang: 'hi', quality: 500 },
      { id: 'hi-x-best', lang: 'hi-IN', quality: 400 }])
    const speaker = createEngineSpeaker(e)
    await speaker.speak(LINE)
    expect(e.said).toEqual([['पाँच सौ रुपये', 'hi-x-best', 0.9]])
    expect((await speaker.listVoices()).map((v) => [v.id, v.recommended, v.local])).toEqual([
      ['hi-x-best', true, true], ['hi-x-low', false, true], ['hi-other', false, true]])
    speaker.setVoice('hi-x-low')
    await speaker.speak(LINE)
    expect(e.said.at(-1)?.[1]).toBe('hi-x-low')
    expect(createEngineSpeaker(e).selectedVoiceId()).toBe('hi-x-low')     // remembered on this phone
  })

  it('no Hindi voice: nothing is sent to the engine, and it waits about as long as reading takes', async () => {
    vi.useFakeTimers()
    const e = engine([])
    const speaker = createEngineSpeaker(e)
    let done = false
    void speaker.speak(LINE).then(() => { done = true })
    await vi.advanceTimersByTimeAsync(1000)
    expect(done).toBe(false)
    await vi.advanceTimersByTimeAsync(1000)
    expect(done).toBe(true)
    expect(e.said).toEqual([])
    expect(speaker.voiceName()).toBeNull()
  })

  it('an engine that never says it finished does not hold her "haan" back', async () => {
    vi.useFakeTimers()
    const e = { ...engine([{ id: 'hi-x', lang: 'hi-IN', quality: 400 }]), speak: () => new Promise<void>(() => undefined) }
    const speaker = createEngineSpeaker(e)
    let done = false
    void speaker.speak(LINE).then(() => { done = true })
    await vi.advanceTimersByTimeAsync(4000)
    expect(done).toBe(false)                 // still reading, as far as anyone can tell
    await vi.advanceTimersByTimeAsync(2500)  // twice the line's time, and three seconds more
    expect(done).toBe(true)
  })
})
