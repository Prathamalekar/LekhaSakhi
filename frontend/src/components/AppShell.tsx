import { BookOpen, House, Settings, Users, type LucideIcon } from 'lucide-react'
import { useContext, type ReactNode } from 'react'
import { AssistantDock } from './AssistantDock'
import { NavTargets, type NavTarget } from './navTargets'

export type { NavTarget }

const NAV: Array<[NavTarget, string, LucideIcon]> = [
  ['home', 'Home', House], ['members', 'Sadasya', Users], ['ledger', 'Ledger', BookOpen], ['settings', 'Settings', Settings],
]

/** The frame around every screen: brand, group name, and navigation (hidden during a member's turn). */
export function AppShell({ groupName, active, onNav, children, wide = false }: {
  groupName?: string
  active?: NavTarget
  onNav?: (target: NavTarget) => void
  children: ReactNode
  wide?: boolean
}) {
  const allowed = useContext(NavTargets)
  const nav = NAV.filter(([target]) => allowed.includes(target))
  return (
    <div className="min-h-screen pb-24 sm:pb-8">
      <header className="sticky top-0 z-20 border-b border-stone-200/70 bg-[#fbf7ef]/80 backdrop-blur">
        <div className={`mx-auto flex items-center gap-3 px-4 py-3 sm:px-6 ${wide ? 'max-w-6xl' : 'max-w-5xl'}`}>
          <span className="flex size-10 items-center justify-center rounded-2xl bg-gradient-to-br from-emerald-500 to-emerald-800 text-xl font-black text-white shadow-md">
            ले
          </span>
          <div className="min-w-0 flex-1 leading-tight">
            <p className="font-bold text-stone-900">LekhaSakhi</p>
            <p className="truncate text-sm text-stone-500">{groupName ?? 'Samooh ka hisaab'}</p>
          </div>
          {onNav && (
            <nav className="hidden gap-1 sm:flex">
              {nav.map(([target, label, Icon]) => (
                <button key={target} type="button" onClick={() => onNav(target)}
                  className={`inline-flex items-center gap-2 rounded-xl px-3 py-2 font-medium transition
                    ${active === target ? 'bg-emerald-700 text-white shadow' : 'text-stone-600 hover:bg-stone-900/5'}`}>
                  <Icon className="size-4" aria-hidden /> {label}
                </button>
              ))}
            </nav>
          )}
        </div>
      </header>
      <main className={`mx-auto flex flex-col gap-5 px-4 py-6 sm:px-6 ${wide ? 'max-w-6xl' : 'max-w-5xl'}`}>{children}</main>
      <AssistantDock />
      {onNav && (
        <nav className="fixed inset-x-0 bottom-0 z-20 grid border-t border-stone-200 bg-white/95 backdrop-blur sm:hidden"
          style={{ gridTemplateColumns: `repeat(${nav.length}, minmax(0, 1fr))` }}>
          {nav.map(([target, label, Icon]) => (
            <button key={target} type="button" onClick={() => onNav(target)}
              className={`flex flex-col items-center gap-0.5 py-2.5 text-xs font-medium ${active === target ? 'text-emerald-700' : 'text-stone-500'}`}>
              <Icon className="size-5" aria-hidden /> {label}
            </button>
          ))}
        </nav>
      )}
    </div>
  )
}

export function PageTitle({ title, subtitle, actions }: { title: string; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3 animate-fade-up">
      <div>
        <h1 className="text-3xl font-bold tracking-tight text-stone-900 sm:text-4xl">{title}</h1>
        {subtitle && <p className="mt-1 text-lg text-stone-500">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  )
}
