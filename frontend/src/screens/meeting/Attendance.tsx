import { ArrowLeft, Check, UserCheck } from 'lucide-react'
import { useState } from 'react'
import type { Id, Line, Member } from '../../store/types'
import { AppShell, PageTitle } from '../../components/AppShell'
import { Avatar } from '../../components/Avatar'
import { SpokenLine } from '../../components/SpokenLine'
import { Button } from '../../components/ui'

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
    <AppShell groupName={groupName}>
      <PageTitle title="Haazri" subtitle={`Aayi hain: ${present.size} / ${members.length}`}
        actions={<>
          <Button kind="ghost" icon={ArrowLeft} onClick={onBack}>Wapas</Button>
          <Button kind="secondary" icon={UserCheck} onClick={() => setPresent(new Set(members.map((m) => m.id)))}>Sab aayi hain</Button>
        </>} />
      <SpokenLine line={line} speaking={false} />
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {members.map((m) => {
          const on = present.has(m.id)
          return (
            <button key={m.id} type="button" onClick={() => toggle(m.id)} aria-pressed={on}
              className={`flex animate-pop items-center gap-3 rounded-3xl p-4 text-left shadow-sm ring-2 transition active:scale-[0.98]
                ${on ? 'bg-emerald-50 ring-emerald-500' : 'bg-white ring-stone-200 hover:ring-stone-300'}`}>
              <Avatar name={m.name_roman} />
              <span className="min-w-0 flex-1">
                <span className="block truncate text-xl font-semibold">{m.name_roman}</span>
                {m.name_devanagari !== m.name_roman && <span lang="hi" className="text-stone-500">{m.name_devanagari}</span>}
              </span>
              <span className={`flex size-8 items-center justify-center rounded-full transition ${on ? 'bg-emerald-600 text-white' : 'bg-stone-100 text-transparent'}`}>
                <Check className="size-5" aria-hidden />
              </span>
            </button>
          )
        })}
      </div>
      <Button className="sticky bottom-4 py-5 text-2xl" disabled={!present.size || busy} onClick={() => onDone([...present])}>
        Aage → ({present.size} didi)
      </Button>
    </AppShell>
  )
}
