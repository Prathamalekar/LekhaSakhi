// Attendance (section 5): big photo tiles readable from arm's length, tap to mark present.
import { ArrowRight, Check, UserCheck } from 'lucide-react'
import { useState } from 'react'
import { AppShell, PageTitle } from '../../components/AppShell'
import { Avatar } from '../../components/Avatar'
import { SpokenLine } from '../../components/SpokenLine'
import { Button } from '../../components/ui'
import type { Id, Line, Member } from '../../store/types'

/** "जो दीदी आई हैं, उनके नाम पर टैप करें।" Taps only, no listening. */
export function Attendance({ groupName, members, initial, line, busy, onDone, onBack }: {
  groupName: string
  members: Member[]
  initial: Id[]
  line: Line | null
  busy: boolean
  onDone: (presentIds: Id[]) => void
  onBack: () => void
}) {
  const [present, setPresent] = useState<Set<Id>>(new Set(initial))
  const toggle = (id: Id) => {
    const next = new Set(present)
    if (next.has(id)) next.delete(id)
    else next.add(id)
    setPresent(next)
  }

  return (
    <AppShell
      groupName={groupName}
      meetingBar={{
        back: { label: 'Wapas', onClick: onBack },
        next: {
          label: `Aage (${present.size})`,
          icon: ArrowRight,
          disabled: !present.size || busy,
          onClick: () => onDone([...present]),
        },
      }}
    >
      <PageTitle
        title="Haazri"
        subtitle={`Aayi hain: ${present.size} / ${members.length}`}
        actions={
          <Button kind="secondary" icon={UserCheck} onClick={() => setPresent(new Set(members.map((m) => m.id)))}>
            Sab aayi hain
          </Button>
        }
      />

      <SpokenLine line={line} speaking={false} />

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {members.map((m) => {
          const on = present.has(m.id)
          return (
            <button
              key={m.id}
              type="button"
              onClick={() => toggle(m.id)}
              aria-pressed={on}
              className={`flex min-h-[5.5rem] animate-pop items-center gap-3.5 rounded-[1.125rem] border-2 p-4 text-left shadow-[var(--shadow-card)] transition duration-150 active:scale-[0.99] ${
                on
                  ? 'border-in bg-in-soft/65'
                  : 'border-line bg-surface hover:border-primary/40'
              }`}
            >
              <Avatar name={m.name_roman} size="lg" />
              <span className="min-w-0 flex-1">
                <span className="block truncate text-[1.25rem] font-semibold text-ink">{m.name_roman}</span>
                {m.name_devanagari !== m.name_roman && (
                  <span lang="hi" className="block truncate text-[1rem] text-ink-soft">{m.name_devanagari}</span>
                )}
              </span>
              <span
                className={`flex size-9 shrink-0 items-center justify-center rounded-full transition ${
                  on ? 'bg-in text-surface' : 'border border-line bg-ivory text-transparent'
                }`}
              >
                <Check className="size-5" aria-hidden />
              </span>
            </button>
          )
        })}
      </div>
    </AppShell>
  )
}
