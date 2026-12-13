import { useEffect, useMemo, useState } from 'react'
import { qrMatrix } from '../store/offlineApproval'
import { t as tt } from '../i18n'

const QUIET = 4

function pathOf(matrix: boolean[][]): string {
  let d = ''
  matrix.forEach((row, r) => row.forEach((dark, c) => { if (dark) d += `M${c + QUIET} ${r + QUIET}h1v1h-1z` }))
  return d
}

export function QrFrames({ frames, label, intervalMs = 800, ecc = 'M' }: {
  frames: string[]; label: string; intervalMs?: number; ecc?: 'L' | 'M'
}) {
  const drawn = useMemo(() => frames.map((f) => { const m = qrMatrix(f, ecc); return { size: m.length, d: pathOf(m) } }), [frames, ecc])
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
      <svg
        viewBox={`0 0 ${side} ${side}`}
        role="img"
        aria-label={tt(label)}
        shapeRendering="crispEdges"
        className="aspect-square w-full rounded-2xl border border-line bg-surface"
      >
        <rect width={side} height={side} fill="var(--color-surface)" />
        <path d={now.d} fill="var(--color-ink)" />
      </svg>
      {frames.length > 1 && (
        <figcaption className="mt-1.5 text-center text-[0.9375rem] tabular-nums text-ink-soft">
          {shown + 1} / {frames.length}
        </figcaption>
      )}
    </figure>
  )
}
