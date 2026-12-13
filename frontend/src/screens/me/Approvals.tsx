// Her approvals (section 5 & section 11.2): proposals she is asked to sign, read aloud first,
// then her fingerprint, only as herself. Refreshed every 20 seconds while open.
import { Check, CircleCheck, Fingerprint } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { PhoneFrame } from '../../components/PhoneFrame'
import { SignPanel } from '../../components/SignPanel'
import { SpokenLine } from '../../components/SpokenLine'
import { EmptyState, ErrorState, LoadingState } from '../../components/States'
import { SyncBadge } from '../../components/SyncBadge'
import { Button, Card, ErrorNote } from '../../components/ui'
import * as approvals from '../../store/approvals'
import type { Involved, Me, Proposal } from '../../store/types'
import { shown } from '../../store/types'
import { say } from '../../voice/readback'
import type { Speaker } from '../../voice/types'
import { t as tt } from '../../i18n'

const POLL_MS = 20_000

export function Approvals({ me, speaker, onBack }: { me: Me; speaker: Speaker; onBack: () => void }) {
  const [list, setList] = useState<Involved[] | null>(null)
  const [online, setOnline] = useState<boolean | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [adding, setAdding] = useState(false)
  const [passkeyNote, setPasskeyNote] = useState<string | null>(null)

  const refresh = useCallback(() => {
    approvals.mine().then(
      (l) => { setList(l); setOnline(true); setError(null) },
      (err) => { setOnline(false); setError(shown(err)) },
    )
  }, [])

  useEffect(() => {
    const first = setTimeout(refresh, 0)
    const timer = setInterval(refresh, POLL_MS)
    return () => { clearTimeout(first); clearInterval(timer) }
  }, [refresh])

  const changed = (next: Proposal) =>
    setList((l) => l?.map((x) => (x.proposal.id === next.id ? { ...x, proposal: next } : x)) ?? null)

  async function consent(p: Proposal) {
    try {
      changed(await approvals.consent(p.id, 'हाँ'))
    } catch (err) {
      setError(shown(err))
    }
  }

  /** Her fingerprint becomes her signature on this phone (her passkey), once. */
  async function addPasskey() {
    setAdding(true)
    setPasskeyNote(null)
    try {
      void speaker.speak(await approvals.registerPasskey(me.person_id, 'phone'))
      refresh()
    } catch (err) {
      setPasskeyNote(err instanceof approvals.PasskeyError ? err.show : shown(err))
    } finally {
      setAdding(false)
    }
  }

  const open = (list ?? []).filter(({ proposal: p }) => p.status === 'waiting' || p.status === 'draft')
  const needsPasskey = open.some(({ proposal: p }) =>
    p.signers.some((x) => x.person_id === me.person_id && x.why_not === 'no_passkey'),
  )

  return (
    <PhoneFrame
      title={tt('Manzoori')}
      who={me.name}
      online={online}
      speaker={speaker}
      help={say('me_help_approvals')}
      onBack={onBack}
    >
      {online === false && list && (
        <div role="status" className="flex flex-wrap items-center gap-2 rounded-2xl border border-turmeric/50 bg-turmeric-soft px-4 py-3 text-[0.9375rem] text-ink">
          <SyncBadge state="stale" />
          <span>{tt('Internet nahi hai — manzoori ke liye internet ya QR zaroori hai.')}</span>
        </div>
      )}

      {needsPasskey && (
        <Card className="space-y-3 border-turmeric/60 bg-turmeric-soft/60">
          <p className="text-[1rem] font-medium text-ink">{say('me_add_passkey').show}</p>
          <Button icon={Fingerprint} disabled={adding} onClick={() => void addPasskey()}>
            {adding ? tt('Angootha…') : tt('Apna angootha jodiye')}
          </Button>
          {passkeyNote && <p className="text-[0.9375rem] font-medium text-out">{passkeyNote}</p>}
        </Card>
      )}

      {list === null && !error && <LoadingState label={tt('Manzooriyan load ho rahi hain…')} />}
      {list === null && error && <ErrorState message={error} onRetry={refresh} />}

      {list && open.length === 0 && (
        <EmptyState
          icon={CircleCheck}
          title={tt('Koi manzoori baaki nahi')}
          message={say('me_nothing_to_approve').show}
          line={say('me_nothing_to_approve')}
          speaker={speaker}
        />
      )}

      {open.map(({ proposal: p, as }) =>
        as === 'signer' ? (
          <SignPanel key={p.id} proposal={p} speaker={speaker} onChange={changed} speakFirst={false} only={me.person_id} />
        ) : (
          <Card key={p.id} className="space-y-3">
            <SpokenLine line={p.read_back} speaking={false} />
            <p className="text-[1rem] text-ink-soft">{p.status_line.show}</p>
            {as === 'member' && p.needs_consent && !p.consented && (
              <Button kind="yes" icon={Check} className="w-full" onClick={() => void consent(p)}>
                {tt('Haan, meri marzi hai')}
              </Button>
            )}
          </Card>
        ),
      )}

      {list && <ErrorNote>{error}</ErrorNote>}
    </PhoneFrame>
  )
}
