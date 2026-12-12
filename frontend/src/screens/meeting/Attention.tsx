// Needs attention (docs/ANDROID_APP.md section 11.1): what the server refused from this group
// phone's log, each in plain words with its spoken reason ("kyun?"), so an office bearer can put
// it right in the next meeting. Refused events are kept, never silently dropped.
import { ArrowLeft, CircleCheck, CircleHelp } from 'lucide-react'
import { useEffect, useState } from 'react'
import { AppShell, PageTitle } from '../../components/AppShell'
import { Button, Card } from '../../components/ui'
import * as meetingStore from '../../store/meeting'
import type { Speaker } from '../../voice/types'

/** What each kind of refused event was, in a few words. */
const WHAT: Record<meetingStore.Attention['type'], string> = {
  'meeting.started': 'Baithak shuru karna', 'meeting.opened_with_reason': 'Do padadhikariyon se shuru',
  'attendance.marked': 'Haazri', 'turn.started': 'Didi ki baari', 'turn.recorded': 'Baari ki rakam',
  'turn.confirmed': 'Baari ka "haan"', 'turn.corrected': 'Rakam badalna',
  'group_transaction.added': 'Samooh ka paisa', 'group_transaction.answered': 'Samooh ke paise ka "haan"',
  'bank_transaction.recorded': 'Bank ka len-den', 'bank_transaction.answered': 'Bank len-den ka "haan"',
  'loan_request.made': 'Loan ki arzi', 'loan_request.answered': 'Arzi ka "haan"', 'loan_request.decided': 'Samooh ka faisla',
  'loan.disbursement_requested': 'Loan dena', 'withdrawal.requested': 'Bachat se nikaasi', 'proposal.consented': 'Didi ki sahmati',
  'cash.counted': 'Nakad ginti', 'meeting.closed': 'Baithak band karna', 'meeting.seal_requested': 'Mohar',
  'signature.offline': 'QR dastakhat', 'utterance.recorded': 'Baat-cheet',
}

export function Attention({ groupName, speaker, onBack }: { groupName: string; speaker: Speaker; onBack: () => void }) {
  const [items, setItems] = useState<meetingStore.Attention[] | null>(null)
  useEffect(() => {
    let alive = true
    void meetingStore.needsAttention().then((a) => { if (alive) setItems(a) })
    return () => { alive = false }
  }, [])
  return (
    <AppShell groupName={groupName}>
      <PageTitle title="Dhyaan dijiye" subtitle={items ? `${items.length} baatein server ne nahi maani` : undefined}
        actions={<Button kind="ghost" icon={ArrowLeft} onClick={onBack}>Wapas</Button>} />
      {items?.length === 0 && (
        <Card className="flex items-center gap-3 text-emerald-800"><CircleCheck className="size-6" aria-hidden /> Sab theek hai: kuch nahi ruka.</Card>
      )}
      <ul className="space-y-3">
        {items?.map((a) => (
          <li key={a.event_id}>
            <Card className="space-y-2">
              <p className="text-lg font-semibold">{WHAT[a.type]}
                <span className="ml-2 text-base font-normal text-stone-500">{new Date(a.at).toLocaleString('en-IN')}</span></p>
              <p>{a.show ?? 'Server ne mana kiya.'}</p>
              {a.speak && (
                <Button kind="secondary" icon={CircleHelp} onClick={() => { speaker.cancel(); void speaker.speak({ speak: a.speak!, show: a.show ?? '' }) }}>
                  Kyun?
                </Button>
              )}
            </Card>
          </li>
        ))}
      </ul>
    </AppShell>
  )
}
