// The agenda (docs/ANDROID_APP.md section 11.1): today's dues in total, the requests waiting, what
// the group owes its VO or bank, and reminders, each read aloud on a tap, or all in turn.
// The same items and numbers as GET /meetings/{id}/agenda.
import { ArrowLeft, ListChecks, Volume2 } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { AppShell, PageTitle } from '../../components/AppShell'
import { duesTotal } from '../../flow/meetingExtras'
import { Badge, Button, Card, ErrorNote, rupees } from '../../components/ui'
import * as meetingStore from '../../store/meeting'
import type { Agenda as AgendaData, Id } from '../../store/types'
import { shown } from '../../store/types'
import type { Speaker } from '../../voice/types'

type Item = AgendaData['items'][number]

const SECTIONS: Array<[Item['kind'], string]> = [
  ['dues', 'Aaj ki dues'], ['request', 'Faisle ke liye'], ['group_due', 'Samooh ko dena hai'], ['reminder', 'Yaad rakhiye'],
]

export function Agenda({ groupName, meetingId, speaker, onBack }: {
  groupName: string
  meetingId: Id
  speaker: Speaker
  onBack: () => void
}) {
  const [agenda, setAgenda] = useState<AgendaData | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [reading, setReading] = useState(false)
  const stop = useRef(false)

  useEffect(() => {
    let alive = true
    meetingStore.agenda(meetingId).then((a) => { if (alive) setAgenda(a) }, (err) => { if (alive) setError(shown(err)) })
    return () => { alive = false; speaker.cancel() }
  }, [meetingId, speaker])

  async function readAll() {
    if (!agenda) return
    if (reading) { stop.current = true; speaker.cancel(); setReading(false); return }
    stop.current = false
    setReading(true)
    for (const [kind] of SECTIONS) {
      for (const item of agenda.items.filter((i) => i.kind === kind)) {
        if (stop.current) break
        await speaker.speak(item.line)
      }
    }
    setReading(false)
  }

  const items = agenda?.items ?? []
  return (
    <AppShell groupName={groupName}>
      <PageTitle title="Aaj ka agenda" subtitle={agenda ? `Aaj aana hai: ${rupees(duesTotal(items))}` : undefined}
        actions={<>
          <Button kind="secondary" icon={Volume2} disabled={!agenda} onClick={() => void readAll()}>{reading ? 'Rokiye' : 'Sab sunaiye'}</Button>
          <Button kind="ghost" icon={ArrowLeft} onClick={onBack}>Wapas</Button>
        </>} />
      <ErrorNote>{error}</ErrorNote>
      {agenda && items.length === 0 && (
        <Card className="flex items-center gap-3 text-stone-500"><ListChecks className="size-6" aria-hidden /> Aaj ke liye kuch nahi.</Card>
      )}
      <div className="space-y-5">
        {SECTIONS.map(([kind, title]) => {
          const these = items.filter((i) => i.kind === kind)
          if (!these.length) return null
          return (
            <section key={kind} className="space-y-2">
              <h2 className="flex items-center gap-2 text-xl font-bold">{title} <Badge>{these.length}</Badge></h2>
              <ul className="space-y-2">
                {these.map((item, n) => (
                  <li key={`${kind}-${item.member_id ?? item.proposal_id ?? n}`}>
                    <button type="button" onClick={() => { speaker.cancel(); void speaker.speak(item.line) }}
                      className="flex min-h-14 w-full items-center gap-3 rounded-2xl bg-white px-4 py-3 text-left shadow-sm ring-1 ring-stone-200">
                      <Volume2 className="size-5 shrink-0 text-emerald-700" aria-hidden />
                      <span className="text-lg">{item.line.show}</span>
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          )
        })}
      </div>
    </AppShell>
  )
}
