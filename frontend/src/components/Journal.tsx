// Append-only ledger journal: desktop table (>= 768px) and responsive mobile cards (< 768px).
// Corrections are always proposals signed by office bearers (no delete for money).
import { Flag } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import * as books from '../store/console/books'
import type { Group, Id, JournalRow, Proposal } from '../store/types'
import { ApiError } from '../store/types'
import type { Speaker } from '../voice/types'
import { SignPanel } from './SignPanel'
import { Badge, Button, Card, ErrorNote, inputClass, rupees } from './ui'
import { t as tt } from '../i18n'

const KIND: Record<string, string> = {
  opening: 'Shuruaati',
  turn: 'Baari',
  proposal: 'Manzoori',
  reversal: 'Sudhaar',
  adjustment: 'Samaayojan',
}

export function Journal({ group, speaker, meetingOpen }: { group: Group; speaker: Speaker; meetingOpen: boolean }) {
  const [rows, setRows] = useState<JournalRow[]>([])
  const [fixing, setFixing] = useState<Id | null>(null)
  const [reason, setReason] = useState('')
  const [proposal, setProposal] = useState<Proposal | null>(null)
  const [error, setError] = useState<string | null>(null)
  const names = new Map(group.members.map((m) => [m.id, m.name_roman]))

  const load = useCallback(() => books.journal(30).then(setRows, () => setRows([])), [])
  useEffect(() => {
    let alive = true
    books.journal(30).then((r) => { if (alive) setRows(r) }, () => {})
    return () => { alive = false }
  }, [])

  async function propose(entryId: Id) {
    setError(null)
    try {
      setProposal(await books.correction(entryId, reason.trim()))
      setFixing(null)
      setReason('')
    } catch (err) {
      setError(err instanceof ApiError ? err.show : 'Sudhaar ka prastaav nahi ban paaya.')
    }
  }

  return (
    <section className="space-y-3">
      <h2 className="text-[1.25rem] font-semibold text-ink">{tt('Khaate ki entries')}</h2>
      {proposal && (
        <SignPanel
          key={proposal.id}
          proposal={proposal}
          speaker={speaker}
          onChange={(p) => { setProposal(p); if (p.status === 'executed') void load() }}
        />
      )}
      <ErrorNote>{error}</ErrorNote>

      {/* Mobile card list (< md) */}
      <div className="space-y-2.5 md:hidden">
        {rows.length === 0 && (
          <Card className="text-center text-ink-soft">{tt('Abhi koi entry nahi.')}</Card>
        )}
        {rows.map((e) => {
          const canFix = meetingOpen && !e.reversed_by && e.kind !== 'reversal' && e.kind !== 'opening'
          return (
            <Card key={e.id} className="space-y-2.5 p-4">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="text-[1rem] font-semibold text-ink">
                    #{e.seq} · {e.member_id ? names.get(e.member_id) ?? '' : tt('Samooh')}
                  </p>
                  <div className="mt-1 flex flex-wrap items-center gap-1.5">
                    <Badge tone="stone">{KIND[e.kind] ?? e.kind}</Badge>
                    {e.reversed_by && <Badge tone="rose">{tt('Palti gayi')}</Badge>}
                  </div>
                </div>
                <p className="text-[1.25rem] font-bold tabular-nums text-ink">{rupees(e.amount)}</p>
              </div>
              {canFix && (
                fixing === e.id ? (
                  <form className="flex flex-col gap-2 pt-1" onSubmit={(ev) => { ev.preventDefault(); if (reason.trim()) void propose(e.id) }}>
                    <input value={reason} onChange={(ev) => setReason(ev.target.value)} placeholder={tt('Kya galat hai?')} className={inputClass} />
                    <div className="flex gap-2">
                      <Button type="submit" kind="danger" className="flex-1" disabled={!reason.trim()}>{tt('Sudhaar prastaav')}</Button>
                      <Button kind="ghost" onClick={() => setFixing(null)}>{tt('Band')}</Button>
                    </div>
                  </form>
                ) : (
                  <Button kind="ghost" icon={Flag} className="w-full" onClick={() => { setFixing(e.id); setReason('') }}>
                    {tt('Galat hai? Sudhaar maangiye')}
                  </Button>
                )
              )}
            </Card>
          )
        })}
      </div>

      {/* Desktop dense table (>= md) */}
      <Card className="hidden overflow-x-auto p-0 md:block">
        <table className="w-full min-w-[640px] text-left">
          <thead className="bg-ivory text-[0.875rem] font-semibold uppercase tracking-wide text-ink-soft">
            <tr>
              <th className="px-5 py-3">#</th>
              <th className="px-3 py-3">{tt('Prakaar')}</th>
              <th className="px-3 py-3">{tt('Didi')}</th>
              <th className="px-3 py-3 text-right">{tt('Rakam')}</th>
              <th className="px-5 py-3" />
            </tr>
          </thead>
          <tbody className="divide-y divide-line text-[1rem]">
            {rows.map((e) => (
              <tr key={e.id} className="hover:bg-sage/25">
                <td className="px-5 py-3 tabular-nums text-ink-soft">{e.seq}</td>
                <td className="px-3 py-3">
                  <span className="font-medium text-ink">{KIND[e.kind] ?? e.kind}</span>
                  {e.reversed_by && <Badge tone="rose" className="ml-2">{tt('Palti gayi')}</Badge>}
                </td>
                <td className="px-3 py-3 text-ink">{e.member_id ? names.get(e.member_id) ?? '' : tt('Samooh')}</td>
                <td className="px-3 py-3 text-right font-semibold tabular-nums text-ink">{rupees(e.amount)}</td>
                <td className="px-5 py-2.5 text-right">
                  {meetingOpen && !e.reversed_by && e.kind !== 'reversal' && e.kind !== 'opening' && (
                    fixing === e.id ? (
                      <form className="flex items-center justify-end gap-2" onSubmit={(ev) => { ev.preventDefault(); if (reason.trim()) void propose(e.id) }}>
                        <input value={reason} onChange={(ev) => setReason(ev.target.value)} placeholder={tt('Kya galat hai?')} className={`${inputClass} max-w-52 py-2`} />
                        <Button type="submit" kind="danger" disabled={!reason.trim()}>{tt('Prastaav')}</Button>
                      </form>
                    ) : (
                      <Button kind="ghost" icon={Flag} onClick={() => { setFixing(e.id); setReason('') }}>
                        {tt('Sudhaar maangiye')}
                      </Button>
                    )
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {rows.length === 0 && <p className="p-6 text-center text-ink-soft">{tt('Abhi koi entry nahi.')}</p>}
      </Card>

      {!meetingOpen && (
        <p className="text-[0.9375rem] text-ink-soft">
          {tt('Galti ka sudhaar khuli baithak mein, do padadhikari ke angoothe se hota hai.')}
        </p>
      )}
    </section>
  )
}
