// Seal (section 5 & section 7): totals, three fingerprints, stamp moment, offline QR path, BooksCheckCard.
import { BookOpen, House, Stamp } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { AppShell, PageTitle } from '../../components/AppShell'
import { BooksCheckCard } from '../../components/BooksCheckCard'
import { QrApprovalPanel } from '../../components/QrApprovalPanel'
import { SignPanel } from '../../components/SignPanel'
import { LoadingState } from '../../components/States'
import { SyncBadge } from '../../components/SyncBadge'
import { Badge, Button, Card, ErrorNote, rupees } from '../../components/ui'
import { phaseOf } from '../../flow/approvals'
import * as meetingStore from '../../store/meeting'
import { canAskByQr } from '../../store/offlineApproval'
import type { Group, Id, Meeting, Proposal } from '../../store/types'
import { ApiError } from '../../store/types'
import type { Speaker } from '../../voice/types'
import { t as tt } from '../../i18n'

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
  const [qrDone, setQrDone] = useState(false)
  const onQrDone = useCallback(() => setQrDone(true), [])
  const byQr = canAskByQr()

  useEffect(() => {
    let alive = true
    void (async () => {
      try {
        const m = await meetingStore.meeting(meetingId)
        if (!alive) return
        setMeeting(m)
        if (m.status === 'closed') {
          const p = await meetingStore.requestSeal(meetingId)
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
    <AppShell
      groupName={group.name}
      meetingBar={{
        back: { label: tt('Home'), onClick: onHome },
        next: { label: tt('Ledger'), icon: BookOpen, onClick: onLedger },
      }}
    >
      <PageTitle title={meeting ? tt('Baithak {0} ki muhar', meeting.number) : tt('Muhar')} subtitle={meeting?.date} />

      {!meeting && !error && <LoadingState label={tt('Baithak ki jaankaari load ho rahi hai…')} />}

      {meeting && (
        <Card className="flex flex-wrap items-center gap-x-6 gap-y-2 text-[1.0625rem]">
          {facts?.collected !== undefined && (
            <span>{tt('Aaj kul jama')} <b className="tabular-nums text-in">{rupees(facts.collected)}</b></span>
          )}
          <span>{tt('Gina hua nakad')} <b className="tabular-nums text-ink">{rupees(facts?.counted_cash ?? meeting.counted_cash)}</b></span>
          {facts?.present && <span>{tt('Haazir')} <b className="text-ink">{facts.present.length}</b></span>}
          {meeting.verified ? <Badge tone="green">{tt('Teenon ne kholi')}</Badge> : <Badge tone="amber">{tt('Do se khuli:')} {meeting.opening_reason}</Badge>}
          {(facts?.cash_reason || meeting.cash_reason) && (
            <span className="text-ink-soft">{tt('Nakad antar ka kaaran:')} {facts?.cash_reason || meeting.cash_reason}</span>
          )}
        </Card>
      )}

      {sealed ? (
        <div className="animate-pop flex items-center gap-4 rounded-[1.25rem] border-2 border-in bg-in-soft p-6 text-in">
          <span className="flex size-16 shrink-0 items-center justify-center rounded-full bg-in text-surface shadow-[var(--shadow-card)]">
            <Stamp className="size-9" aria-hidden />
          </span>
          <div>
            <p className="text-[1.75rem] font-bold leading-tight">{tt('Muhar lag gayi')}</p>
            <p className="mt-1 text-[1rem] text-ink">
              {tt('Ab is baithak ka hisaab badla nahi ja sakta. Galti ho to sudhaar ki manzoori lagegi.')}
            </p>
          </div>
        </div>
      ) : proposal?.read_back && (
        <SignPanel key={proposal.id} proposal={proposal} speaker={speaker} onChange={(p) => void changed(p)} />
      )}

      {!sealed && byQr && proposal && meeting?.status === 'closed' && (
        <QrApprovalPanel
          meetingId={meetingId}
          subject="meeting.seal_requested"
          speaker={speaker}
          startOpen={!proposal.read_back}
          onDone={onQrDone}
        />
      )}

      {!sealed && qrDone && (
        <Card className="space-y-2 border-primary/35 bg-sage/45">
          <SyncBadge state="waiting" />
          <p className="text-[1rem] text-ink">
            {tt('Teenon ne haan kaha (jaanch baaki). Internet aate hi phone bhej dega aur muhar lag jaayegi.')}
          </p>
        </Card>
      )}

      <ErrorNote>{error}</ErrorNote>
      {sealed && <BooksCheckCard speaker={speaker} />}

      <div className="flex flex-wrap gap-2.5">
        <Button icon={House} onClick={onHome}>{tt('Home')}</Button>
        <Button kind="secondary" icon={BookOpen} onClick={onLedger}>{tt('Ledger')}</Button>
      </div>
    </AppShell>
  )
}
