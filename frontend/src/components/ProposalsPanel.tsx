// Requests made in this meeting that still wait for the office bearers' fingerprints.
import { ChevronRight } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { phaseOf } from '../flow/approvals'
import * as approvals from '../store/approvals'
import type { Id, Proposal } from '../store/types'
import type { Listener, Speaker } from '../voice/types'
import { SignPanel } from './SignPanel'
import { Badge } from './ui'
import { t as tt } from '../i18n'

export function ProposalsPanel({ meetingId, speaker, listener = null, refreshKey = 0, onDecided, skip = [] }: {
  meetingId: Id
  speaker: Speaker
  listener?: Listener | null
  refreshKey?: number
  onDecided?: () => void
  skip?: string[]
}) {
  const [list, setList] = useState<Proposal[]>([])
  const [open, setOpen] = useState<Id | null>(null)
  const [decided, setDecided] = useState<{ show: string; ok: boolean } | null>(null)   // what the last one came to

  const load = useCallback(() => approvals.list(meetingId).then(setList, () => setList([])), [meetingId])

  useEffect(() => {
    let alive = true
    approvals.list(meetingId).then((l) => { if (alive) setList(l) }, () => { if (alive) setList([]) })
    return () => { alive = false }
  }, [meetingId, refreshKey])

  const shown = list.filter((p) => !skip.includes(p.kind))
  if (!shown.length && !decided) return null

  function changed(next: Proposal) {
    setList((all) => all.map((p) => (p.id === next.id ? next : p)))
    if (phaseOf(next) !== 'signing') {
      setDecided({ show: next.status_line.show, ok: phaseOf(next) === 'done' || phaseOf(next) === 'held' })
      setTimeout(() => setDecided(null), 8000)
      onDecided?.()
      setTimeout(() => void load(), 2500)
    }
  }

  return (
    <section className="space-y-3">
      {decided && (
        <p role="status" className={`rounded-2xl px-4 py-3 text-[1.0625rem] font-semibold ${decided.ok ? 'bg-in-soft text-in' : 'bg-out-soft text-out'}`}>
          {tt(decided.show)}
        </p>
      )}
      {shown.length > 0 && (
        <h2 className="flex items-center gap-2 text-[1.25rem] font-semibold text-ink">
          <span>{tt('Manzoori baaki')}</span>
          <Badge tone="amber">{shown.length}</Badge>
        </h2>
      )}
      {shown.map((p) =>
        open === p.id ? (
          <SignPanel key={p.id} proposal={p} speaker={speaker} listener={listener} onChange={changed} />
        ) : (
          <button
            key={p.id}
            type="button"
            onClick={() => setOpen(p.id)}
            className="flex min-h-14 w-full flex-wrap items-center justify-between gap-2 rounded-2xl border border-turmeric/60 bg-turmeric-soft px-4 py-3.5 text-left transition hover:brightness-95"
          >
            <span className="text-[1.0625rem] font-semibold text-ink">{p.read_back.show}</span>
            <span className="shrink-0 text-[0.9375rem] font-medium text-ink-soft">{p.status_line.show}</span>
            <span className="flex w-full items-center justify-end gap-1 text-[0.9375rem] font-semibold text-primary">
              {tt('Suniye aur faisla kijiye')} <ChevronRight className="size-4" aria-hidden />
            </span>
          </button>
        ),
      )}
    </section>
  )
}
