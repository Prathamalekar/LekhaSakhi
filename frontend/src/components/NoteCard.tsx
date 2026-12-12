import { CircleCheck, CircleHelp, Gavel, HandCoins, ListTodo, MessageSquareText, TriangleAlert, CalendarDays, type LucideIcon } from 'lucide-react'
import type { ReadbackSection } from '../store/types'
import { Badge } from './ui'

const LOOK: Record<string, { title: string; icon: LucideIcon }> = {
  decisions: { title: 'Faisle', icon: Gavel },
  loan_requests: { title: 'Loan ki maang', icon: HandCoins },
  issues: { title: 'Samasyaayein', icon: TriangleAlert },
  action_items: { title: 'Kise kya karna hai', icon: ListTodo },
  next_meeting: { title: 'Agli baithak', icon: CalendarDays },
  discussion: { title: 'Baatcheet', icon: MessageSquareText },
  uncertain: { title: 'Saaf nahi tha (jaanchiye)', icon: CircleHelp },
}

/** One notes section: highlighted while it is being read, with numbered items. */
export function NoteCard({ section, active, pickable, chosen, onPick }: {
  section: ReadbackSection
  active: boolean
  pickable: boolean
  chosen: number | null
  onPick: (number: number) => void
}) {
  const look = LOOK[section.key] ?? { title: section.key, icon: MessageSquareText }
  const Icon = look.icon
  const approved = section.status === 'approved'
  return (
    <section className={`animate-fade-up rounded-3xl bg-white p-5 shadow-sm ring-2 transition
      ${active ? 'scale-[1.01] ring-sky-400 shadow-lg shadow-sky-900/10' : approved ? 'ring-emerald-300' : 'ring-stone-200/70'}`}>
      <header className="mb-3 flex items-center gap-3">
        <span className={`flex size-10 items-center justify-center rounded-2xl ${section.kind === 'uncertain' ? 'bg-amber-100 text-amber-700' : 'bg-emerald-100 text-emerald-700'}`}>
          <Icon className="size-5" aria-hidden />
        </span>
        <h3 className="flex-1 text-xl font-bold">{look.title}</h3>
        {approved ? <Badge tone="green"><CircleCheck className="size-4" aria-hidden /> Haan</Badge>
          : active ? <Badge tone="sky">Padh rahe hain…</Badge> : <Badge>Baaki</Badge>}
      </header>
      <ol className="space-y-2">
        {section.items.map((item) => (
          <li key={item.id}>
            <button type="button" disabled={!pickable} onClick={() => onPick(item.number)}
              className={`flex w-full items-start gap-3 rounded-2xl p-2 text-left transition
                ${chosen === item.number ? 'bg-amber-100 ring-2 ring-amber-400' : pickable ? 'hover:bg-stone-50 ring-1 ring-stone-200' : ''}
                disabled:cursor-default`}>
              <span className="flex size-7 shrink-0 items-center justify-center rounded-full bg-stone-100 text-sm font-bold text-stone-600">{item.number}</span>
              <span lang="hi" className="text-lg leading-snug text-stone-800">{item.show}</span>
            </button>
          </li>
        ))}
      </ol>
    </section>
  )
}
