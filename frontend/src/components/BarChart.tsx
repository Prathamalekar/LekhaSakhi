// Plain SVG bar chart for Reports (no chart library). Always shows its period label and legend
// so green/red never carry meaning without words.
import { rupees } from '../design/tokens'
import { t as tt } from '../i18n'

export interface BarDatum {
  label: string
  inAmount: number
  outAmount?: number
}

export function BarChart({ title, period, data, inLabel = 'Jama', outLabel = 'Kharch', summary }: {
  title: string
  period: string
  data: BarDatum[]
  inLabel?: string
  outLabel?: string
  summary?: string
}) {
  const hasOut = data.some((d) => (d.outAmount ?? 0) > 0)
  const max = Math.max(1, ...data.flatMap((d) => [d.inAmount, d.outAmount ?? 0]))
  const width = 320
  const height = 164
  const padTop = 18
  const padBottom = 30
  const plotH = height - padTop - padBottom
  const slotW = data.length > 0 ? width / data.length : width

  return (
    <figure className="space-y-3 rounded-[1.125rem] border border-line bg-surface p-4 shadow-[var(--shadow-card)] sm:p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="text-[1.125rem] font-semibold text-ink">{tt(title)}</h3>
        <span className="rounded-full bg-sage px-2.5 py-0.5 text-[0.875rem] font-semibold text-primary-deep">{tt(period)}</span>
      </div>

      {data.length === 0 ? (
        <p className="py-6 text-center text-[0.9375rem] text-ink-soft">{tt('Is samay mein koi darj rakam nahi hai.')}</p>
      ) : (
        <svg viewBox={`0 0 ${width} ${height}`} className="w-full overflow-visible" role="img" aria-label={`${title} (${period})`}>
          <title>{`${title} — ${period}`}</title>
          {/* Subtle horizontal guidelines */}
          {[0, 0.5, 1].map((frac) => {
            const y = padTop + plotH * (1 - frac)
            return (
              <line key={frac} x1={0} x2={width} y1={y} y2={y} stroke="var(--color-line)" strokeWidth="1" strokeDasharray={frac === 0 ? undefined : '3 3'} />
            )
          })}

          {data.map((d, i) => {
            const cx = slotW * i + slotW / 2
            const barW = hasOut ? Math.min(18, slotW * 0.28) : Math.min(28, slotW * 0.44)
            const inH = Math.max(d.inAmount > 0 ? 4 : 0, Math.round((d.inAmount / max) * plotH))
            const outH = Math.max((d.outAmount ?? 0) > 0 ? 4 : 0, Math.round(((d.outAmount ?? 0) / max) * plotH))
            const inX = hasOut ? cx - barW - 2 : cx - barW / 2
            const outX = cx + 2
            return (
              <g key={`${d.label}-${i}`}>
                {inH > 0 && (
                  <rect
                    x={inX}
                    y={padTop + plotH - inH}
                    width={barW}
                    height={inH}
                    rx={4}
                    fill="var(--color-in)"
                  >
                    <title>{`${d.label} ${inLabel}: ${rupees(d.inAmount)}`}</title>
                  </rect>
                )}
                {hasOut && outH > 0 && (
                  <rect
                    x={outX}
                    y={padTop + plotH - outH}
                    width={barW}
                    height={outH}
                    rx={4}
                    fill="var(--color-out)"
                  >
                    <title>{`${d.label} ${outLabel}: ${rupees(d.outAmount)}`}</title>
                  </rect>
                )}
                <text
                  x={cx}
                  y={height - 8}
                  textAnchor="middle"
                  fontSize="11"
                  fill="var(--color-ink-soft)"
                >
                  {tt(d.label)}
                </text>
              </g>
            )
          })}
        </svg>
      )}

      <div className="flex flex-wrap items-center gap-4 text-[0.875rem] text-ink-soft">
        <span className="inline-flex items-center gap-1.5">
          <span className="size-3 rounded-sm bg-in" aria-hidden />
          {tt(inLabel)}
        </span>
        {hasOut && (
          <span className="inline-flex items-center gap-1.5">
            <span className="size-3 rounded-sm bg-out" aria-hidden />
            {tt(outLabel)}
          </span>
        )}
      </div>

      {summary && (
        <figcaption className="rounded-xl bg-turmeric-soft px-3.5 py-2.5 text-[0.9375rem] font-medium text-ink">
          {tt(summary)}
        </figcaption>
      )}
    </figure>
  )
}
