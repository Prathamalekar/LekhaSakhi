// The books, newest first: every entry with its number. A wrong one is fixed by reversing it, which
// needs a reason and two office bearers' fingerprints, during an open meeting.
import { Undo2 } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import * as books from '../store/console/books'
import { ApiError } from '../store/types'
import type { Group, Id, JournalRow, Proposal } from '../store/types'
import type { Speaker } from '../voice/types'
import { SignPanel } from './SignPanel'
import { Badge, Button, Card, ErrorNote, inputClass, rupees } from './ui'

const KIND: Record<string, string> = { opening: 'Shuruaati', turn: 'Baari', proposal: 'Manzoori', reversal: 'Sudhaar', adjustment: 'Samaayojan' }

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
      <h2 className="text-xl font-bold text-stone-800">Khaate ki entries</h2>
      {proposal && <SignPanel key={proposal.id} proposal={proposal} speaker={speaker}
        onChange={(p) => { setProposal(p); if (p.status === 'executed') void load() }} />}
      <ErrorNote>{error}</ErrorNote>
      <Card className="overflow-x-auto p-0">
        <table className="w-full min-w-[640px] text-left">
          <thead className="bg-stone-50 text-sm uppercase tracking-wide text-stone-500">
            <tr><th className="px-5 py-3">#</th><th className="px-3 py-3">Prakaar</th><th className="px-3 py-3">Didi</th>
              <th className="px-3 py-3 text-right">Rakam</th><th className="px-5 py-3" /></tr>
          </thead>
          <tbody className="text-lg">
            {rows.map((e) => (
              <tr key={e.id} className="border-t border-stone-100">
                <td className="px-5 py-2.5 tabular-nums text-stone-500">{e.seq}</td>
                <td className="px-3">{KIND[e.kind] ?? e.kind}{e.reversed_by && <> <Badge tone="rose">Palti gayi</Badge></>}</td>
                <td className="px-3">{e.member_id ? names.get(e.member_id) ?? '' : 'Samooh'}</td>
                <td className="px-3 text-right tabular-nums">{rupees(e.amount)}</td>
                <td className="px-5 py-2 text-right">
                  {meetingOpen && !e.reversed_by && e.kind !== 'reversal' && e.kind !== 'opening' && (fixing === e.id ? (
                    <form className="flex gap-2" onSubmit={(ev) => { ev.preventDefault(); if (reason.trim()) void propose(e.id) }}>
                      <input value={reason} onChange={(ev) => setReason(ev.target.value)} placeholder="Kya galat hai?" className={`${inputClass} py-2 text-base`} />
                      <Button type="submit" kind="danger" disabled={!reason.trim()}>Prastaav</Button>
                    </form>
                  ) : (
                    <Button kind="ghost" icon={Undo2} className="px-3 py-1.5 text-base" onClick={() => { setFixing(e.id); setReason('') }}>Sudhaariye</Button>
                  ))}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {rows.length === 0 && <p className="p-6 text-center text-stone-500">Abhi koi entry nahi.</p>}
      </Card>
      {!meetingOpen && <p className="text-stone-500">Galti ka sudhaar khuli baithak mein, do padadhikari ke angoothe se hota hai.</p>}
    </section>
  )
}
