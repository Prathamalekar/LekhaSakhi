import {
  CalendarDays,
  CircleCheck,
  CircleHelp,
  Gavel,
  HandCoins,
  ListTodo,
  MessageSquareText,
  TriangleAlert,
  type LucideIcon,
} from 'lucide-react'
import type { ReadbackSection } from '../store/types'
import { Badge } from './ui'
import { t as tt } from '../i18n'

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
    <section
      className={`animate-fade-up rounded-[1.125rem] border-2 bg-surface p-5 shadow-[var(--shadow-card)] transition duration-150 ${
        active
          ? 'border-primary ring-2 ring-primary/20'
          : approved
            ? 'border-in/45'
            : 'border-line'
      }`}
    >
      <header className="mb-3 flex items-center gap-3">
        <span
          className={`flex size-10 shrink-0 items-center justify-center rounded-xl ${
            section.kind === 'uncertain' ? 'bg-turmeric-soft text-ink' : 'bg-sage text-primary'
          }`}
        >
          <Icon className="size-5" aria-hidden />
        </span>
        <h3 className="min-w-0 flex-1 text-[1.125rem] font-semibold text-ink">{tt(look.title)}</h3>
        {approved ? (
          <Badge tone="green"><CircleCheck className="size-4" aria-hidden /> {tt('Haan')}</Badge>
        ) : active ? (
          <Badge tone="primary">{tt('Padh rahe hain…')}</Badge>
        ) : (
          <Badge>{tt('Baaki')}</Badge>
        )}
      </header>
      <ol className="space-y-2">
        {section.items.map((item) => (
          <li key={item.id}>
            <button
              type="button"
              disabled={!pickable}
              onClick={() => onPick(item.number)}
              className={`flex min-h-12 w-full items-start gap-3 rounded-2xl p-2.5 text-left transition ${
                chosen === item.number
                  ? 'border-2 border-turmeric bg-turmeric-soft'
                  : pickable
                    ? 'border border-line hover:bg-sage/35'
                    : ''
              } disabled:cursor-default`}
            >
              <span className="flex size-7 shrink-0 items-center justify-center rounded-full bg-ivory text-[0.875rem] font-bold text-ink-soft border border-line">
                {item.number}
              </span>
              <span lang="hi" className="text-[1rem] leading-snug text-ink">{item.show}</span>
            </button>
          </li>
        ))}
      </ol>
    </section>
  )
}
