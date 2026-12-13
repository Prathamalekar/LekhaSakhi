// "Raseed aur sandesh" (notify): every member's receipt goes by itself after her "haan" (with her
// consent and number), and reminders the day before. This shows what was sent, what waits and why
// one failed: kinds and statuses only, never the words or the amounts.
import { CheckCircle2, Clock, MessageCircle, RefreshCw, XCircle } from 'lucide-react'
import { useEffect, useState } from 'react'
import { AppShell, PageTitle, type NavTarget } from '../../components/AppShell'
import { EmptyState, ErrorState, LoadingState } from '../../components/States'
import { Badge, Button, Card } from '../../components/ui'
import * as notify from '../../store/console/notify'
import type { Group, MessageRow } from '../../store/types'
import { shown } from '../../store/types'
import { t as tt } from '../../i18n'

const KIND: Record<string, string> = { receipt: 'Raseed', reminder: 'Baithak ki yaad', due: 'Kisht ki yaad', balance_call: 'Balance call' }
const CHANNEL: Record<string, string> = { whatsapp: 'WhatsApp', voice_note: 'Awaaz sandesh', call: 'Call' }
const STATUS: Record<string, [string, 'green' | 'amber' | 'rose' | 'stone']> = {
  sent: ['Gaya', 'green'],
  queued: ['Intezaar', 'amber'],
  failed: ['Nahi gaya', 'rose'],
  not_set: ['Twilio set nahi', 'stone'],
  no_phone: ['Number nahi', 'stone'],
  late: ['Der ho gayi', 'stone'],
}
const WHY: Record<string, string> = {
  timeout: 'samay khatam', rate_limit: 'bahut zyada sandesh', server: 'Twilio mein dikkat', unavailable: 'Twilio band',
  rejected: 'chaabi galat', invalid: 'Twilio ne mana kiya', nothing: 'kuch bhejne ko nahi',
}

/** Why it did not go. "invalid:63007" is Twilio's own error number: look it up in Twilio's console, Monitor, Errors. */
function why(error: string): string {
  const twilio = /^invalid:(\d+)$/.exec(error)
  return twilio ? tt('Twilio ne mana kiya (code {0})', twilio[1]) : tt(WHY[error] ?? error)
}

export function MessagesLog({ group, onNav }: { group: Group; onNav: (target: NavTarget) => void }) {
  const [rows, setRows] = useState<MessageRow[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [version, setVersion] = useState(0)

  useEffect(() => {
    let alive = true
    notify.messages().then((r) => { if (alive) setRows(r) }, (e) => { if (alive) setError(shown(e)) })
    return () => { alive = false }
  }, [version])

  const name = (id: string) => group.members.find((m) => m.id === id)?.name_roman ?? '—'
  const icon = (status: string) => status === 'sent' ? CheckCircle2 : status === 'queued' ? Clock : XCircle

  return (
    <AppShell groupName={group.name} active="home" onNav={onNav}>
      <PageTitle title={tt('Raseed aur sandesh')}
        subtitle={tt('Har “haan” ke baad raseed apne aap jaati hai (didi ki sahmati aur number ho to)')}
        actions={<Button kind="secondary" icon={RefreshCw} onClick={() => { setRows(null); setVersion((v) => v + 1) }}>{tt('Taaza')}</Button>} />
      {!rows && !error && <LoadingState label={tt('Sandesh dekh rahe hain…')} />}
      {error && <ErrorState message={error} />}
      {rows && rows.length === 0 && (
        <EmptyState icon={MessageCircle} title={tt('Abhi koi sandesh nahi')}
          message={tt('Sadasya mein didi ka mobile aur WhatsApp ki “haan” likhiye; agli “haan” par raseed jaayegi.')} />
      )}
      {rows && rows.length > 0 && (
        <ul className="space-y-2">
          {rows.map((r) => {
            const [label, tone] = STATUS[r.status] ?? [r.status, 'stone']
            const Icon = icon(r.status)
            return (
              <li key={r.id}>
                <Card className="flex items-center gap-3 py-3">
                  <Icon className={`size-5 shrink-0 ${tone === 'green' ? 'text-in' : tone === 'rose' ? 'text-out' : 'text-ink-soft'}`} aria-hidden />
                  <div className="min-w-0 flex-1">
                    <p className="font-semibold text-ink">{name(r.member_id)} · {tt(KIND[r.kind] ?? r.kind)}</p>
                    <p className="text-[0.875rem] text-ink-soft">
                      {tt(CHANNEL[r.channel] ?? r.channel)} · {new Date(r.created_at).toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })}
                      {r.error ? ` · ${why(r.error)}` : ''}
                    </p>
                  </div>
                  <Badge tone={tone}>{tt(label)}</Badge>
                </Card>
              </li>
            )
          })}
        </ul>
      )}
    </AppShell>
  )
}
