// Opening quorum (section 5): three rings filling as office bearers sign, plus offline QR path.
import { DoorOpen, Mic, Plus, UserCog } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { AppShell, PageTitle } from '../../components/AppShell'
import { QrApprovalPanel } from '../../components/QrApprovalPanel'
import { SignPanel } from '../../components/SignPanel'
import { LoadingState } from '../../components/States'
import { Button, Card, ErrorNote, inputClass } from '../../components/ui'
import { canOpenWithTwo, phaseOf } from '../../flow/approvals'
import * as approvals from '../../store/approvals'
import * as meetingStore from '../../store/meeting'
import { canAskByQr } from '../../store/offlineApproval'
import type { Group, Meeting, OfficeBearers, Proposal } from '../../store/types'
import { ApiError } from '../../store/types'
import type { Listener, Speaker } from '../../voice/types'
import { t as tt } from '../../i18n'

function message(err: unknown): string {
  return err instanceof ApiError ? err.show : 'Kuch gadbad hui. Dobara koshish kijiye.'
}

export function Quorum({ group, meeting, speaker, listener, onOpened, onBack, onRestart, onOfficeBearers }: {
  group: Group
  meeting: Meeting
  speaker: Speaker
  listener: Listener | null
  onOpened: (m: Meeting) => void
  onBack: () => void
  onRestart: () => void
  onOfficeBearers: () => void
}) {
  const [proposal, setProposal] = useState<Proposal | null>(null)
  const [bearers, setBearers] = useState<OfficeBearers | null>(null)
  const [reason, setReason] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [loaded, setLoaded] = useState(false)
  const byQr = canAskByQr()

  useEffect(() => {
    let alive = true
    Promise.all([
      approvals.officeBearers(),
      meeting.opening_proposal_id ? approvals.proposal(meeting.opening_proposal_id) : Promise.resolve(null),
    ])
      .then(([ob, p]) => { if (alive) { setBearers(ob); setProposal(p) } })
      .catch((err) => { if (alive && !(byQr && err instanceof ApiError && err.status === 0)) setError(message(err)) })
      .finally(() => { if (alive) setLoaded(true) })
    return () => { alive = false }
  }, [meeting.opening_proposal_id, byQr])

  const openedByQr = useCallback(() => {
    meetingStore.meeting(meeting.id).then(onOpened, (err) => setError(message(err)))
  }, [meeting.id, onOpened])

  async function changed(next: Proposal) {
    setProposal(next)
    if (phaseOf(next) === 'done') {
      try { onOpened(await meetingStore.meeting(meeting.id)) } catch (err) { setError(message(err)) }
    }
  }

  async function openWithTwo() {
    if (!reason.trim()) return
    setBusy(true)
    setError(null)
    try {
      onOpened(await meetingStore.openWithTwo(meeting.id, reason.trim()))
    } catch (err) {
      setError(message(err))
    } finally {
      setBusy(false)
    }
  }

  async function sayReason() {
    if (!listener) return
    speaker.cancel()
    const heard = await listener.listen({ timeoutMs: 8000 })
    if (heard.kind === 'heard') setReason(heard.alternatives[0]?.text ?? '')
  }

  const missing = bearers && (bearers.office_bearers.length < 3 || bearers.office_bearers.some((b) => !b.has_passkey))
  const stopped = proposal && phaseOf(proposal) === 'stopped'

  return (
    <AppShell groupName={group.name} meetingBar={{ back: { label: tt('Home'), onClick: onBack } }}>
      <PageTitle
        title={tt('Baithak {0} kholiye', meeting.number)}
        subtitle={proposal && proposal.required_count < 3
          ? tt('{0} padadhikari ka angootha kaafi hai', proposal.required_count)
          : tt('Teenon padadhikari apna angootha lagayein')}
      />

      {!loaded && <LoadingState label={tt('Manzoori ki sthiti load ho rahi hai…')} />}

      {missing && (
        <Card className="space-y-3 border-turmeric/60 bg-turmeric-soft/70">
          <p className="text-[1.0625rem] font-medium text-ink">
            {bearers!.office_bearers.length < 3
              ? tt('Pehle Adhyaksh, Sachiv aur Koshadhyaksh chuniye.')
              : tt('In padadhikari ka phone abhi juda nahi: {0}.', bearers!.office_bearers.filter((b) => !b.has_passkey).map((b) => b.name).join(', '))}
          </p>
          <Button icon={UserCog} onClick={onOfficeBearers}>{tt('Padadhikari aur angootha')}</Button>
        </Card>
      )}

      {proposal && <SignPanel key={proposal.id} proposal={proposal} speaker={speaker} onChange={(p) => void changed(p)} />}

      {byQr && loaded && meeting.status === 'opening' && (
        <QrApprovalPanel meetingId={meeting.id} subject="meeting.started" speaker={speaker} startOpen={!proposal} onDone={openedByQr} />
      )}

      {(stopped || (!proposal && bearers)) && (
        <Card className="space-y-3">
          <p className="text-[1.0625rem] text-ink">
            {tt('Kholne ki manzoori ab nahi chal rahi')}{proposal ? ` (${proposal.status_line.show})` : ''}{tt('. Nayi baithak shuru kijiye.')}
          </p>
          <Button icon={Plus} onClick={onRestart}>{tt('Nayi baithak')}</Button>
        </Card>
      )}

      {canOpenWithTwo(proposal) && (
        <Card className="space-y-3 border-turmeric/60">
          <h2 className="text-[1.25rem] font-semibold text-ink">{tt('Sirf do padadhikari aayi hain?')}</h2>
          <p className="text-[0.9375rem] text-ink-soft">{tt('Kaaran boliye ya likhiye. Baithak khulegi, par “do se khuli” likhi jaayegi.')}</p>
          <form className="flex flex-col gap-2.5 sm:flex-row" onSubmit={(e) => { e.preventDefault(); void openWithTwo() }}>
            <input
              lang="hi"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder={tt('Jaise: Rekha ji bimaar hain')}
              className={`${inputClass} min-w-0 flex-1`}
            />
            {listener && <Button kind="secondary" icon={Mic} onClick={() => void sayReason()}>{tt('Boliye')}</Button>}
            <Button kind="accent" type="submit" icon={DoorOpen} disabled={busy || !reason.trim()}>
              {tt('Kaaran ke saath kholiye')}
            </Button>
          </form>
        </Card>
      )}

      <ErrorNote>{error}</ErrorNote>
    </AppShell>
  )
}
