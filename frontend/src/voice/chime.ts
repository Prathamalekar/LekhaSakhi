// Success and error tones made with Web Audio, so no audio files are needed.
let ctx: AudioContext | null = null

/** Call from a tap: browsers only allow audio after the user has touched the page. */
export function unlockAudio(): void {
  try {
    ctx ??= new AudioContext()
    if (ctx.state === 'suspended') void ctx.resume()
  } catch {
    ctx = null
  }
}

export function chime(kind: 'ok' | 'error'): void {
  if (!ctx) return
  const notes = kind === 'ok' ? [660, 880] : [330, 247]
  const start = ctx.currentTime
  notes.forEach((freq, i) => {
    const osc = ctx!.createOscillator()
    const gain = ctx!.createGain()
    osc.type = 'sine'
    osc.frequency.value = freq
    const t = start + i * 0.15
    gain.gain.setValueAtTime(0.0001, t)
    gain.gain.exponentialRampToValueAtTime(0.25, t + 0.02)
    gain.gain.exponentialRampToValueAtTime(0.0001, t + 0.25)
    osc.connect(gain).connect(ctx!.destination)
    osc.start(t)
    osc.stop(t + 0.3)
  })
}
