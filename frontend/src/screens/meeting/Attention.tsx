// Needs attention (docs/ANDROID_APP.md section 11.1): refused offline events with spoken "kyun?".
import { Check, CircleCheck, CircleHelp } from 'lucide-react'
import { useEffect, useState } from 'react'
import { AppShell, PageTitle } from '../../components/AppShell'
import { EmptyState, LoadingState } from '../../components/States'
import { SyncBadge } from '../../components/SyncBadge'
import { Button, Card } from '../../components/ui'
import * as meetingStore from '../../store/meeting'
import type { Speaker } from '../../voice/types'
import { t as tt } from '../../i18n'

const WHAT: Record<meetingStore.Attention['type'], string> = {
  'meeting.started': 'Baithak shuru karna',
  'meeting.opened_with_reason': 'Do padadhikariyon se shuru',
  'attendance.marked': 'Haazri',
  'turn.started': 'Didi ki baari',
  'turn.recorded': 'Baari ki rakam',
  'turn.confirmed': 'Baari ka "haan"',
  'turn.corrected': 'Rakam badalna',
  'group_transaction.added': 'Samooh ka paisa',
  'group_transaction.answered': 'Samooh ke paise ka "haan"',
  'bank_transaction.recorded': 'Bank ka len-den',
  'bank_transaction.answered': 'Bank len-den ka "haan"',
  'loan_request.made': 'Loan ki arzi',
  'loan_request.answered': 'Arzi ka "haan"',
  'loan_request.decided': 'Samooh ka faisla',
  'loan.disbursement_requested': 'Loan dena',
  'withdrawal.requested': 'Bachat se nikaasi',
  'proposal.consented': 'Didi ki sahmati',
  'cash.counted': 'Nakad ginti',
  'meeting.closed': 'Baithak band karna',
  'meeting.seal_requested': 'Mohar',
  'signature.offline': 'QR dastakhat',
  'utterance.recorded': 'Baat-cheet',
}

export function Attention({ groupName, speaker, onBack }: { groupName: string; speaker: Speaker; onBack: () => void }) {
  const [items, setItems] = useState<meetingStore.Attention[] | null>(null)
  useEffect(() => {
    let alive = true
    void meetingStore.needsAttention().then((a) => { if (alive) setItems(a) })
    return () => { alive = false }
  }, [])
  const dismiss = async (eventId: string) => {
    await meetingStore.dismissAttention(eventId)
    setItems((now) => now?.filter((a) => a.event_id !== eventId) ?? null)
  }

  return (
    <AppShell groupName={groupName} meetingBar={{ back: { label: tt('Wapas'), onClick: onBack } }}>
      <PageTitle
        title={tt('Dhyaan dijiye')}
        subtitle={items ? tt('{0} baatein server ne nahi maani', items.length) : undefined}
      />

      {items === null && <LoadingState label={tt('Jaanch ho rahi hai…')} />}

      {items?.length === 0 && (
        <EmptyState
          icon={CircleCheck}
          title={tt('Sab theek hai')}
          message={tt('Kuch bhi nahi ruka — saari entries sync ho chuki hain.')}
        />
      )}

      <ul className="space-y-3">
        {items?.map((a) => (
          <li key={a.event_id}>
            <Card className="space-y-2.5 border-out/30">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-[1.0625rem] font-semibold text-ink">{tt(WHAT[a.type])}</p>
                <SyncBadge state="failed" />
              </div>
              <p className="text-[0.875rem] text-ink-soft">{new Date(a.at).toLocaleString('en-IN')}</p>
              <p className="text-[1rem] text-ink">{a.show ?? tt('Server ne mana kiya.')}</p>
              <div className="flex flex-wrap gap-2">
                {a.speak && (
                  <Button
                    kind="secondary"
                    icon={CircleHelp}
                    onClick={() => { speaker.cancel(); void speaker.speak({ speak: a.speak!, show: a.show ?? '' }) }}
                  >
                    {tt('Kyun?')}
                  </Button>
                )}
                <Button kind="secondary" icon={Check} onClick={() => void dismiss(a.event_id)}>
                  {tt('Samajh gayi, hataiye')}
                </Button>
              </div>
            </Card>
          </li>
        ))}
      </ul>
    </AppShell>
  )
}
