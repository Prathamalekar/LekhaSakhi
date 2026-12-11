const COLORS = [
  'from-emerald-400 to-teal-600', 'from-amber-400 to-orange-600', 'from-rose-400 to-pink-600',
  'from-sky-400 to-indigo-600', 'from-violet-400 to-purple-600', 'from-lime-400 to-green-600',
  'from-fuchsia-400 to-rose-600', 'from-cyan-400 to-sky-600',
]

/** A coloured circle with her initials; the colour is stable for a name. */
export function Avatar({ name, size = 'md' }: { name: string; size?: 'sm' | 'md' | 'lg' }) {
  const hash = [...name].reduce((h, c) => (h * 31 + (c.codePointAt(0) ?? 0)) >>> 0, 7)
  const initials = name.trim().split(/\s+/).map((w) => w[0]).slice(0, 2).join('').toUpperCase()
  const sizes = { sm: 'size-9 text-sm', md: 'size-12 text-lg', lg: 'size-16 text-2xl' }
  return (
    <span aria-hidden className={`inline-flex shrink-0 items-center justify-center rounded-full bg-gradient-to-br font-bold text-white shadow-sm ${COLORS[hash % COLORS.length]} ${sizes[size]}`}>
      {initials || '?'}
    </span>
  )
}
