// The switch between the languages there are files for (i18n/*.json): one small button that names
// the next language (हिंदी while English shows, EN while Hindi shows), so the header keeps room for
// the screen's title. With Marathi too (mr.json) it goes round: English, हिंदी, मराठी.
import { Languages } from 'lucide-react'
import { i18n, setLanguage, useLanguage } from '../i18n'

export function LanguageSwitch() {
  const now = useLanguage()
  const all = i18n.available
  if (all.length < 2) return null
  const next = all[(all.findIndex((l) => l.code === now) + 1) % all.length]
  return (
    <button type="button" onClick={() => setLanguage(next.code)} aria-label={`Language: ${next.name}`}
      className="flex min-h-10 shrink-0 items-center gap-1.5 rounded-full border border-line bg-surface px-3 text-[0.875rem] font-semibold text-ink transition hover:bg-sage/30">
      <Languages className="size-4 text-primary" aria-hidden />
      <span lang={next.code}>{next.code === 'en' ? 'EN' : next.name}</span>
    </button>
  )
}
