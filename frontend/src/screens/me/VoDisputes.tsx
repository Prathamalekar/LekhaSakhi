// The VO's side of disputes (federation.disputes): what members of its groups chose to send it, in
// their words, and the VO's advice back. Never a balance; the SHG still settles each one in its own
// meeting. Office bearers of the VO write the advice.
import { MessageSquareReply } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Badge, Button, Card, ErrorNote, inputClass } from '../../components/ui'
import * as fed from '../../store/federation'
import type { EscalatedDispute, Id } from '../../store/types'
import { shown } from '../../store/types'
import type { Speaker } from '../../voice/types'
import { t as tt } from '../../i18n'

export function VoDisputes({ voId, speaker }: { voId: Id; speaker: Speaker }) {
  const [rows, setRows] = useState<EscalatedDispute[]>([])
  const [writing, setWriting] = useState<Id | null>(null)
  const [said, setSaid] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [version, setVersion] = useState(0)

  useEffect(() => {
    let alive = true
    fed.escalatedDisputes(voId).then((r) => { if (alive) setRows(r) }, (e) => { if (alive) setError(shown(e)) })
    return () => { alive = false }
  }, [voId, version])

  async function send(id: Id) {
    setError(null)
    try {
      const r = await fed.advise(voId, id, said.trim())
      speaker.cancel()
      void speaker.speak(r.line)
      setWriting(null)
      setSaid('')
      setVersion((v) => v + 1)
    } catch (err) {
      setError(shown(err))
    }
  }

  if (!rows.length && !error) return null
  return (
    <section className="space-y-2.5">
      <h3 className="text-[1.125rem] font-semibold text-ink">{tt('Didiyon ki shikayatein')}</h3>
      {rows.map((d) => (
        <Card key={d.dispute_id} className="space-y-2">
          <div className="flex items-start justify-between gap-2">
            <p className="font-semibold text-ink">{d.shg_name}</p>
            <Badge tone={d.vo_advice ? 'green' : 'amber'}>{d.vo_advice ? tt('Salah di') : tt('{0} din se', d.days_waiting)}</Badge>
          </div>
          <p className="text-[1rem] text-ink">“{d.said}”</p>
          {d.escalation_said && <p className="text-[0.9375rem] text-ink-soft">{tt('VO ko kyun: “')}{d.escalation_said}”</p>}
          {d.vo_advice && <p className="rounded-xl bg-sage/50 px-3 py-2 text-[0.9375rem] text-ink">{tt('Salah:')} {d.vo_advice}</p>}
          {!d.vo_advice && writing !== d.dispute_id && (
            <Button kind="secondary" icon={MessageSquareReply} className="w-full" onClick={() => { setWriting(d.dispute_id); setSaid('') }}>
              {tt('Salah likhiye')}
            </Button>
          )}
          {writing === d.dispute_id && (
            <div className="space-y-2">
              <textarea value={said} rows={3} maxLength={500} onChange={(e) => setSaid(e.target.value)}
                placeholder={tt('Samooh agli baithak mein kya dekhe')} className={inputClass} />
              <Button className="w-full" disabled={!said.trim()} onClick={() => void send(d.dispute_id)}>{tt('Salah bhejiye')}</Button>
            </div>
          )}
        </Card>
      ))}
      <ErrorNote>{error}</ErrorNote>
    </section>
  )
}
