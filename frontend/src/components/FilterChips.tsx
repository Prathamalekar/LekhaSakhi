
import { t as tt } from '../i18n'// Accessible filter pill row (e.g. Aaj / Is hafte / Is mahine / Sab).
export interface FilterOption<T extends string> {
  value: T
  label: string
}

export function FilterChips<T extends string>({
  options,
  value,
  onChange,
  label = 'Filter',
}: {
  options: FilterOption<T>[]
  value: T
  onChange: (next: T) => void
  label?: string
}) {
  return (
    <div role="group" aria-label={tt(label)} className="flex flex-wrap gap-2">
      {options.map((opt) => {
        const active = opt.value === value
        return (
          <button
            key={opt.value}
            type="button"
            aria-pressed={active}
            onClick={() => onChange(opt.value)}
            className={`min-h-12 rounded-full px-4 py-2 text-[0.9375rem] font-semibold transition duration-150 ${
              active
                ? 'bg-primary text-surface shadow-[var(--shadow-card)]'
                : 'border border-line bg-surface text-ink-soft hover:bg-sage/45 hover:text-ink'
            }`}
          >
            {tt(opt.label)}
          </button>
        )
      })}
    </div>
  )
}
