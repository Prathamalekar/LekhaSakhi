// Accessible search input with clear button (section 3.4).
import { Search, X } from 'lucide-react'
import { inputClass } from '../design/tokens'
import { t as tt } from '../i18n'

export function SearchField({
  value,
  onChange,
  placeholder = 'Khojiye…',
  ariaLabel = 'Khojiye',
}: {
  value: string
  onChange: (next: string) => void
  placeholder?: string
  ariaLabel?: string
}) {
  return (
    <div className="relative">
      <Search className="pointer-events-none absolute left-3.5 top-1/2 size-5 -translate-y-1/2 text-ink-soft" aria-hidden />
      <input
        type="search"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={tt(placeholder)}
        aria-label={tt(ariaLabel)}
        className={`${inputClass} pl-11 pr-11`}
      />
      {value && (
        <button
          type="button"
          onClick={() => onChange('')}
          aria-label={tt('Saaf karein')}
          className="absolute right-2 top-1/2 flex size-9 -translate-y-1/2 items-center justify-center rounded-full text-ink-soft hover:bg-sage/50 hover:text-ink"
        >
          <X className="size-4" aria-hidden />
        </button>
      )}
    </div>
  )
}
