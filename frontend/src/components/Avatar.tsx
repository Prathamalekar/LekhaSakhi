// Solid, high-contrast initials avatar grounded in the Lekha Sakhi palette (no gradients).
const TONES = [
  'bg-primary text-surface',
  'bg-primary-deep text-surface',
  'bg-in text-surface',
  'bg-sage text-primary-deep border border-primary/20',
  'bg-turmeric text-ink',
]

/** A coloured circle with her initials; the colour is stable for a name. */
export function Avatar({ name, size = 'md' }: { name: string; size?: 'sm' | 'md' | 'lg' }) {
  const hash = [...name].reduce((h, c) => (h * 31 + (c.codePointAt(0) ?? 0)) >>> 0, 7)
  const initials = name.trim().split(/\s+/).map((w) => w[0]).slice(0, 2).join('').toUpperCase()
  const sizes = { sm: 'size-9 text-[0.875rem]', md: 'size-12 text-[1.0625rem]', lg: 'size-16 text-[1.375rem]' }
  return (
    <span aria-hidden className={`inline-flex shrink-0 items-center justify-center rounded-full font-bold ${TONES[hash % TONES.length]} ${sizes[size]}`}>
      {initials || '?'}
    </span>
  )
}
