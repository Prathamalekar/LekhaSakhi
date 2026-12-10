// Her own phone (section 11.2), as far as A1 goes: her savings and loan, each number spoken when
// tapped and only to her, and the proposals she is asked to sign. The full Khata, Loan, Approvals
// and Privacy screens come in A7; signing with her fingerprint on Android comes in A5.
import { useEffect, useState } from 'react'
import { AppShell, PageTitle } from '../../components/AppShell'
import { Card, ErrorNote, rupees } from '../../components/ui'
import * as approvals from '../../store/approvals'
import * as mine from '../../store/me'
import type { Involved, Me, Position } from '../../store/types'
import { shown } from '../../store/types'
import { createBrowserSpeaker } from '../../voice/speaker'

const speaker = createBrowserSpeaker()

export function MeHome({ me }: { me: Me }) {
  const [position, setPosition] = useState<Position | null>(null)
  const [asked, setAsked] = useState<Involved[]>([])
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let alive = true
    if (me.member_id) {
      mine.myPosition(me.member_id).then((p) => { if (alive) setPosition(p) }, (err) => { if (alive) setError(shown(err)) })
    }
    approvals.mine().then((list) => { if (alive) setAsked(list) }, () => { if (alive) setAsked([]) })
    return () => { alive = false }
  }, [me.member_id])

  async function say(kind: 'savings' | 'loan') {
    if (!me.member_id) return
    try {
      void speaker.speak((await mine.sayBalance(me.member_id, kind)).line)
    } catch (err) {
      setError(shown(err))
    }
  }

  return (
    <AppShell groupName={me.name}>
      <PageTitle title="Mera khata" subtitle="Kisi bhi rakam ko chhuiye, woh sirf aapko sunayi jaayegi." />
      {position && (
        <div className="grid grid-cols-2 gap-3">
          <button type="button" onClick={() => void say('savings')} className="rounded-2xl bg-white p-5 text-left shadow-sm ring-1 ring-stone-200">
            <p className="text-stone-500">Bachat</p>
            <p className="text-4xl font-bold text-emerald-800">{rupees(position.savings_total)}</p>
          </button>
          <button type="button" onClick={() => void say('loan')} className="rounded-2xl bg-white p-5 text-left shadow-sm ring-1 ring-stone-200">
            <p className="text-stone-500">Loan</p>
            <p className="text-4xl font-bold text-stone-900">{rupees(position.loan)}</p>
          </button>
        </div>
      )}
      {asked.length > 0 && (
        <Card className="space-y-2">
          <h2 className="text-xl font-bold">Manzoori ke liye ({asked.length})</h2>
          {asked.map(({ proposal }) => (
            <p key={proposal.id} className="text-lg">{proposal.read_back.show} · <span className="text-stone-500">{proposal.status_line.show}</span></p>
          ))}
        </Card>
      )}
      <ErrorNote>{error}</ErrorNote>
    </AppShell>
  )
}
