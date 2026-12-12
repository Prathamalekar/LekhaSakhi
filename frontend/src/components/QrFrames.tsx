// qr.show (section 6): a payload's frames as QR codes, one after another, so a long ask or answer
// fits on a phone screen. The other phone keeps reading until it has every frame, in any order.
import { useEffect, useMemo, useState } from 'react'
import { qrMatrix } from '../store/offlineApproval'

const QUIET = 4   // modules of white around the code, as the QR standard asks

function pathOf(matrix: boolean[][]): string {
  let d = ''
  matrix.forEach((row, r) => row.forEach((dark, c) => { if (dark) d += `M${c + QUIET} ${r + QUIET}h1v1h-1z` }))
  return d
}

export function QrFrames({ frames, label, intervalMs = 800 }: { frames: string[]; label: string; intervalMs?: number }) {
  const drawn = useMemo(() => frames.map((f) => { const m = qrMatrix(f); return { size: m.length, d: pathOf(m) } }), [frames])
  const [tick, setTick] = useState(0)

  useEffect(() => {
    if (frames.length < 2) return
    const timer = setInterval(() => setTick((n) => n + 1), intervalMs)
    return () => clearInterval(timer)
  }, [frames, intervalMs])

  const shown = drawn.length ? tick % drawn.length : 0
  const now = drawn[shown]
  if (!now) return null
  const side = now.size + QUIET * 2
  return (
    <figure className="mx-auto w-full max-w-md">
      <svg viewBox={`0 0 ${side} ${side}`} role="img" aria-label={label} shapeRendering="crispEdges"
        className="aspect-square w-full rounded-xl bg-white ring-1 ring-stone-200">
        <rect width={side} height={side} fill="#fff" />
        <path d={now.d} fill="#000" />
      </svg>
      {frames.length > 1 && (
        <figcaption className="mt-1 text-center text-stone-500 tabular-nums">{shown + 1} / {frames.length}</figcaption>
      )}
    </figure>
  )
}
