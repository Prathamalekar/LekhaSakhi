// Agenda (docs/ANDROID_APP.md section 11.1): today's dues, requests, group dues, and reminders.
import { ListChecks, Volume2 } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { AppShell, PageTitle } from '../../components/AppShell'
import { EmptyState, ErrorState, LoadingState } from '../../components/States'
import { Badge, Button, rupees } from '../../components/ui'
import { duesTotal } from '../../flow/meetingExtras'
import * as meetingStore from '../../store/meeting'
import type { Agenda as AgendaData, Id } from '../../store/types'
import { shown } from '../../store/types'
import type { Speaker } from '../../voice/types'
import { t as tt } from '../../i18n'

type Item = AgendaData['items'][number]

const SECTIONS: Array<[Item['kind'], string]> = [
  ['dues', 'Aaj ki dues'],
  ['request', 'Faisle ke liye'],
  ['group_due', 'Samooh ko dena hai'],
  ['reminder', 'Yaad rakhiye'],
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
    meetingStore.agenda(meetingId).then(
      (a) => { if (alive) setAgenda(a) },
      (err) => { if (alive) setError(shown(err)) },
    )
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
    <AppShell groupName={groupName} meetingBar={{ back: { label: tt('Wapas'), onClick: onBack } }}>
      <PageTitle
        title={tt('Aaj ka agenda')}
        subtitle={agenda ? tt('Aaj aana hai: {0}', rupees(duesTotal(items))) : undefined}
        actions={
          <Button kind="secondary" icon={Volume2} disabled={!agenda} onClick={() => void readAll()}>
            {reading ? tt('Rokiye') : tt('Sab sunaiye')}
          </Button>
        }
      />

      {!agenda && !error && <LoadingState label={tt('Aaj ka agenda load ho raha hai…')} />}
      {error && <ErrorState message={error} />}

      {agenda && items.length === 0 && (
        <EmptyState icon={ListChecks} title={tt('Aaj ke liye kuch nahi')} message="Koi dues ya reminder baaki nahi hai." />
      )}

      <div className="space-y-5">
        {SECTIONS.map(([kind, title]) => {
          const these = items.filter((i) => i.kind === kind)
          if (!these.length) return null
          return (
            <section key={kind} className="space-y-2.5">
              <h2 className="flex items-center gap-2 text-[1.25rem] font-semibold text-ink">
                <span>{tt(title)}</span>
                <Badge tone="primary">{these.length}</Badge>
              </h2>
              <ul className="space-y-2">
                {these.map((item, n) => (
                  <li key={`${kind}-${item.member_id ?? item.proposal_id ?? n}`}>
                    <button
                      type="button"
                      aria-label={item.line.speak}
                      onClick={() => { speaker.cancel(); void speaker.speak(item.line) }}
                      className="flex min-h-14 w-full items-center gap-3 rounded-2xl border border-line bg-surface px-4 py-3 text-left shadow-[var(--shadow-card)] transition hover:border-primary/40"
                    >
                      <Volume2 className="size-5 shrink-0 text-primary" aria-hidden />
                      <span className="text-[1.0625rem] font-medium text-ink">{item.line.show}</span>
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
