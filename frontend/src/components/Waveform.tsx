import { t as tt } from '../i18n'
// Voice activity waveform (SVG/bars). Animates smoothly when active and reduced-motion is off;
// renders as a calm static bar pattern when reduced-motion is preferred or inactive.
const LARGE_HEIGHTS = [10, 18, 28, 16, 36, 22, 42, 30, 18, 38, 26, 14, 32, 20, 12]
const SMALL_HEIGHTS = [8, 16, 22, 14, 10]

export function Waveform({ active = true, size = 'lg', tone = 'primary' }: {
  active?: boolean
  size?: 'sm' | 'lg'
  tone?: 'primary' | 'light' | 'turmeric'
}) {
  const heights = size === 'sm' ? SMALL_HEIGHTS : LARGE_HEIGHTS
  const barColor =
    tone === 'light' ? 'bg-surface' : tone === 'turmeric' ? 'bg-turmeric' : 'bg-primary'
  const barWidth = size === 'sm' ? 'w-[3px]' : 'w-[4px]'
  const gap = size === 'sm' ? 'gap-[3px]' : 'gap-[5px]'
  const wrapHeight = size === 'sm' ? 'h-6' : 'h-12'

  return (
    <span
      role="img"
      aria-label={active ? tt('Awaaz sun rahi hoon') : tt('Mic shant hai')}
      className={`inline-flex items-center justify-center ${gap} ${wrapHeight}`}
    >
      {heights.map((h, i) => (
        <span
          key={i}
          style={{
            height: `${h}px`,
            animationDelay: active ? `${(i % 5) * 140}ms` : undefined,
          }}
          className={`rounded-full ${barWidth} ${barColor} origin-center transition-transform duration-200 ${active ? 'animate-wave-bar' : 'opacity-45'}`}
        />
      ))}
    </span>
  )
}
