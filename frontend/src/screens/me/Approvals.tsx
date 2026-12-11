// Her approvals (section 11.2): proposals she is asked to sign, each read aloud first; then haan
// or nahi (with a reason) and her fingerprint, only as herself. A request made for her (a loan, a
// withdrawal) asks for her own "haan". Refreshed every 20 seconds while open.
import { Check } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { PhoneFrame } from '../../components/PhoneFrame'
import { SignPanel } from '../../components/SignPanel'
import { SpokenLine } from '../../components/SpokenLine'
import { Button, Card, ErrorNote } from '../../components/ui'
import * as approvals from '../../store/approvals'
import type { Involved, Me, Proposal } from '../../store/types'
import { shown } from '../../store/types'
import { say } from '../../voice/readback'
import type { Speaker } from '../../voice/types'

const POLL_MS = 20_000

export function Approvals({ me, speaker, onBack }: { me: Me; speaker: Speaker; onBack: () => void }) {
  const [list, setList] = useState<Involved[] | null>(null)
  const [online, setOnline] = useState<boolean | null>(null)
  const [error, setError] = useState<string | null>(null)

  const refresh = useCallback(() => {
    approvals.mine().then((l) => { setList(l); setOnline(true) }, (err) => { setOnline(false); setError(shown(err)) })
  }, [])

  useEffect(() => {
    const first = setTimeout(refresh, 0)
    const timer = setInterval(refresh, POLL_MS)
    return () => { clearTimeout(first); clearInterval(timer) }
  }, [refresh])

  const changed = (next: Proposal) => setList((l) => l?.map((x) => (x.proposal.id === next.id ? { ...x, proposal: next } : x)) ?? null)

  async function consent(p: Proposal) {
    try {
      changed(await approvals.consent(p.id, 'हाँ'))
    } catch (err) {
      setError(shown(err))
    }
  }

  const open = (list ?? []).filter(({ proposal: p }) => p.status === 'waiting' || p.status === 'draft')
  return (
    <PhoneFrame title="Manzoori" who={me.name} online={online} speaker={speaker} help={say('me_help_approvals')} onBack={onBack}>
      {list && open.length === 0 && <p className="rounded-2xl bg-white p-4 ring-1 ring-stone-200">{say('me_nothing_to_approve').show}</p>}
      {open.map(({ proposal: p, as }) => as === 'signer' ? (
        <SignPanel key={p.id} proposal={p} speaker={speaker} onChange={changed} speakFirst={false} only={me.person_id} />
      ) : (
        <Card key={p.id} className="space-y-3">
          <SpokenLine line={p.read_back} speaking={false} />
          <p className="text-stone-600">{p.status_line.show}</p>
          {as === 'member' && p.needs_consent && !p.consented && (
            <Button kind="yes" icon={Check} onClick={() => void consent(p)}>Haan, meri marzi hai</Button>
          )}
        </Card>
      ))}
      <ErrorNote>{error}</ErrorNote>
    </PhoneFrame>
  )
}
