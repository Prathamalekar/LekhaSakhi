// Opening the meeting: the three office bearers each touch their fingerprint. If only two came,
// they open it with a spoken reason, and the meeting is marked as opened by two.
import { ArrowLeft, DoorOpen, Mic, Plus, UserCog } from 'lucide-react'
import { useEffect, useState } from 'react'
import * as approvals from '../../store/approvals'
import * as meetingStore from '../../store/meeting'
import { ApiError } from '../../store/types'
import type { Group, Meeting, OfficeBearers, Proposal } from '../../store/types'
import { AppShell, PageTitle } from '../../components/AppShell'
import { SignPanel } from '../../components/SignPanel'
import { Button, Card, ErrorNote, inputClass } from '../../components/ui'
import { canOpenWithTwo, phaseOf } from '../../flow/approvals'
import type { Listener, Speaker } from '../../voice/types'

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

  useEffect(() => {
    let alive = true
    Promise.all([approvals.officeBearers(),
      meeting.opening_proposal_id ? approvals.proposal(meeting.opening_proposal_id) : Promise.resolve(null)])
      .then(([ob, p]) => { if (alive) { setBearers(ob); setProposal(p) } })
      .catch((err) => { if (alive) setError(message(err)) })
    return () => { alive = false }
  }, [meeting.opening_proposal_id])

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
    <AppShell groupName={group.name}>
      <PageTitle title={`Baithak ${meeting.number} kholiye`} subtitle="Teenon padadhikari apna angootha lagayein"
        actions={<Button kind="ghost" icon={ArrowLeft} onClick={onBack}>Home</Button>} />

      {missing && (
        <Card className="space-y-3 bg-amber-50 ring-amber-200">
          <p className="text-lg text-amber-950">
            {bearers!.office_bearers.length < 3
              ? 'Pehle Adhyaksh, Sachiv aur Koshadhyaksh chuniye.'
              : `In padadhikari ka phone abhi juda nahi: ${bearers!.office_bearers.filter((b) => !b.has_passkey).map((b) => b.name).join(', ')}.`}
          </p>
          <Button icon={UserCog} onClick={onOfficeBearers}>Padadhikari aur angootha</Button>
        </Card>
      )}

      {proposal && <SignPanel key={proposal.id} proposal={proposal} speaker={speaker} onChange={(p) => void changed(p)} />}

      {(stopped || (!proposal && bearers)) && (
        <Card className="space-y-3">
          <p className="text-lg text-stone-700">Kholne ki manzoori ab nahi chal rahi{proposal ? ` (${proposal.status_line.show})` : ''}. Nayi baithak shuru kijiye.</p>
          <Button icon={Plus} onClick={onRestart}>Nayi baithak</Button>
        </Card>
      )}

      {canOpenWithTwo(proposal) && (
        <Card className="space-y-3 ring-amber-200">
          <h2 className="text-xl font-bold text-stone-900">Sirf do padadhikari aayi hain?</h2>
          <p className="text-stone-600">Kaaran boliye ya likhiye. Baithak khulegi, par "do se khuli" likhi jaayegi.</p>
          <form className="flex flex-col gap-2 sm:flex-row" onSubmit={(e) => { e.preventDefault(); void openWithTwo() }}>
            <input lang="hi" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Jaise: Rekha ji bimaar hain"
              className={`${inputClass} min-w-0 flex-1`} />
            {listener && <Button kind="secondary" icon={Mic} onClick={() => void sayReason()}>Boliye</Button>}
            <Button kind="accent" type="submit" icon={DoorOpen} disabled={busy || !reason.trim()}>Kaaran ke saath kholiye</Button>
          </form>
        </Card>
      )}

      <ErrorNote>{error}</ErrorNote>
    </AppShell>
  )
}
