// Requests made in this meeting that still wait for the office bearers' fingerprints. A meeting
// cannot close while any waits, so they are shown on the member grid and at the cash count.
import { useCallback, useEffect, useState } from 'react'
import * as approvals from '../store/approvals'
import type { Id, Proposal } from '../store/types'
import { phaseOf } from '../flow/approvals'
import type { Speaker } from '../voice/types'
import { SignPanel } from './SignPanel'

export function ProposalsPanel({ meetingId, speaker, refreshKey = 0, onDecided, skip = [] }: {
  meetingId: Id
  speaker: Speaker
  refreshKey?: number
  onDecided?: () => void
  skip?: string[]          // kinds shown elsewhere (the opening on its own screen)
}) {
  const [list, setList] = useState<Proposal[]>([])
  const [open, setOpen] = useState<Id | null>(null)

  const load = useCallback(() => approvals.list(meetingId).then(setList, () => setList([])), [meetingId])

  useEffect(() => {
    let alive = true
    approvals.list(meetingId).then((l) => { if (alive) setList(l) }, () => { if (alive) setList([]) })
    return () => { alive = false }
  }, [meetingId, refreshKey])

  const shown = list.filter((p) => !skip.includes(p.kind))
  if (!shown.length) return null

  function changed(next: Proposal) {
    setList((all) => all.map((p) => (p.id === next.id ? next : p)))
    if (phaseOf(next) !== 'signing') {
      onDecided?.()
      setTimeout(() => void load(), 2500)       // let her hear the result, then tidy the list
    }
  }

  return (
    <section className="space-y-3">
      <h2 className="text-xl font-bold text-stone-800">Manzoori baaki ({shown.length})</h2>
      {shown.map((p) => open === p.id ? (
        <SignPanel key={p.id} proposal={p} speaker={speaker} onChange={changed} />
      ) : (
        <button key={p.id} type="button" onClick={() => setOpen(p.id)}
          className="flex w-full items-center justify-between gap-3 rounded-2xl bg-amber-50 p-4 text-left ring-1 ring-amber-200 hover:bg-amber-100">
          <span className="text-lg font-semibold text-amber-950">{p.read_back.show}</span>
          <span className="shrink-0 text-amber-800">{p.status_line.show}</span>
        </button>
      ))}
    </section>
  )
}
