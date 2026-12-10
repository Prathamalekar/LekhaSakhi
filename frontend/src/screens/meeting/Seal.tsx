// The seal: the meeting's totals, tied to the books' hash, signed by the three office bearers.
// After it, any change to this meeting's money shows up in "Hisaab jaanchiye".
import { BookOpen, House, Stamp } from 'lucide-react'
import { useEffect, useState } from 'react'
import * as meetingStore from '../../store/meeting'
import { ApiError } from '../../store/types'
import type { Group, Id, Meeting, Proposal } from '../../store/types'
import { AppShell, PageTitle } from '../../components/AppShell'
import { BooksCheckCard } from '../../components/BooksCheckCard'
import { SignPanel } from '../../components/SignPanel'
import { Badge, Button, Card, ErrorNote, rupees } from '../../components/ui'
import { phaseOf } from '../../flow/approvals'
import type { Speaker } from '../../voice/types'

export function Seal({ group, meetingId, speaker, onHome, onLedger }: {
  group: Group
  meetingId: Id
  speaker: Speaker
  onHome: () => void
  onLedger: () => void
}) {
  const [meeting, setMeeting] = useState<Meeting | null>(null)
  const [proposal, setProposal] = useState<Proposal | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let alive = true
    void (async () => {
      try {
        const m = await meetingStore.meeting(meetingId)
        if (!alive) return
        setMeeting(m)
        if (m.status === 'closed') {
          const p = await meetingStore.requestSeal(meetingId)        // the waiting seal, or a new one with today's totals
          if (alive) setProposal(p)
        }
      } catch (err) {
        if (alive) setError(err instanceof ApiError ? err.show : 'Kuch gadbad hui.')
      }
    })()
    return () => { alive = false }
  }, [meetingId])

  async function changed(next: Proposal) {
    setProposal(next)
    if (phaseOf(next) === 'done') setMeeting(await meetingStore.meeting(meetingId))
  }

  const sealed = meeting?.status === 'sealed'
  const facts = proposal?.payload as { collected?: number; counted_cash?: number; cash_reason?: string; present?: string[] } | undefined

  return (
    <AppShell groupName={group.name}>
      <PageTitle title={meeting ? `Baithak ${meeting.number} ki muhar` : 'Muhar'} subtitle={meeting?.date} />

      {meeting && (
        <Card className="flex flex-wrap items-center gap-x-6 gap-y-2 text-lg">
          {facts?.collected !== undefined && <span>Aaj kul jama <b className="tabular-nums">{rupees(facts.collected)}</b></span>}
          <span>Gina hua nakad <b className="tabular-nums">{rupees(facts?.counted_cash ?? meeting.counted_cash)}</b></span>
          {facts?.present && <span>Haazir <b>{facts.present.length}</b></span>}
          {meeting.verified ? <Badge tone="green">Teenon ne kholi</Badge> : <Badge tone="amber">Do se khuli: {meeting.opening_reason}</Badge>}
          {(facts?.cash_reason || meeting.cash_reason) && <span className="text-stone-600">Nakad antar ka kaaran: {facts?.cash_reason || meeting.cash_reason}</span>}
        </Card>
      )}

      {sealed ? (
        <div className="animate-pop flex items-center gap-4 rounded-3xl bg-emerald-50 p-6 text-emerald-950 ring-2 ring-emerald-400">
          <Stamp className="size-12 text-emerald-700" aria-hidden />
          <div>
            <p className="text-3xl font-bold">Muhar lag gayi</p>
            <p className="text-lg">Ab is baithak ka hisaab badla nahi ja sakta. Galti ho to sudhaar ki manzoori lagegi.</p>
          </div>
        </div>
      ) : proposal && (
        <SignPanel key={proposal.id} proposal={proposal} speaker={speaker} onChange={(p) => void changed(p)} />
      )}

      <ErrorNote>{error}</ErrorNote>
      {sealed && <BooksCheckCard speaker={speaker} />}

      <div className="flex flex-wrap gap-3">
        <Button icon={House} onClick={onHome}>Home</Button>
        <Button kind="secondary" icon={BookOpen} onClick={onLedger}>Ledger</Button>
      </div>
    </AppShell>
  )
}
