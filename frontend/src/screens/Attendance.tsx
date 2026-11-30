import { useState } from 'react'
import type { Line, Member } from '../api/types'
import { SpokenLine } from '../components/SpokenLine'
import { Button } from '../components/ui'

/** "जो दीदी आई हैं, उनके नाम पर टैप करें।" Taps only, no listening. */
export function Attendance({ members, initial, line, busy, onDone }: {
  members: Member[]
  initial: number[]
  line: Line | null
  busy: boolean
  onDone: (presentIds: number[]) => void
}) {
  const [present, setPresent] = useState<Set<number>>(new Set(initial))
  const toggle = (id: number) => {
    const next = new Set(present)
    if (next.has(id)) next.delete(id)
    else next.add(id)
    setPresent(next)
  }
  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-5 p-6">
      <SpokenLine line={line} speaking={false} />
      <div className="flex items-center justify-between">
        <p className="text-xl text-stone-700">Aayi hain: <b>{present.size}</b> / {members.length}</p>
        <Button kind="secondary" onClick={() => setPresent(new Set(members.map((m) => m.id)))}>Sab aayi hain</Button>
      </div>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        {members.map((m) => {
          const on = present.has(m.id)
          return (
            <button key={m.id} type="button" onClick={() => toggle(m.id)} aria-pressed={on}
              className={`rounded-2xl border-2 p-4 text-left transition ${on ? 'border-emerald-600 bg-emerald-100' : 'border-stone-300 bg-white'}`}>
              <span className="block text-2xl font-semibold">{on ? '✓ ' : ''}{m.name_roman}</span>
              <span lang="hi" className="text-lg text-stone-500">{m.name_devanagari}</span>
            </button>
          )
        })}
      </div>
      <Button className="py-5 text-2xl" disabled={!present.size || busy} onClick={() => onDone([...present])}>
        Aage →
      </Button>
    </div>
  )
}
