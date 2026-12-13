// The switch between the languages there are files for (i18n/*.json): English | हिंदी, and
// Marathi too once mr.json is added.
import { i18n, setLanguage, useLanguage } from '../i18n'

export function LanguageSwitch() {
  const now = useLanguage()
  return (
    <div role="group" aria-label="Language" className="flex shrink-0 overflow-hidden rounded-full border border-line bg-surface text-[0.875rem] font-semibold">
      {i18n.available.map((l) => (
        <button key={l.code} type="button" aria-pressed={now === l.code} onClick={() => setLanguage(l.code)}
          className={`min-h-10 px-3 transition ${now === l.code ? 'bg-primary text-surface' : 'text-ink hover:bg-sage/30'}`}>
          {l.code === 'en' ? 'EN' : l.name}
        </button>
      ))}
    </div>
  )
}
