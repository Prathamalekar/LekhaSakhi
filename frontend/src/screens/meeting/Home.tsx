// Group phone Home (section 5): group totals, next/open meeting, last seal,
// one big "Meeting shuru kariye" CTA, past meetings, a practice meeting and the receipts' status.
import {
  CircleCheck,
  FileText,
  History,
  Landmark,
  MessageCircle,
  Mic,
  PiggyBank,
  Play,
  PlayCircle,
  Plus,
  Stamp,
  TriangleAlert,
  UserPlus,
  Users,
  Vault,
} from 'lucide-react'
import { useState } from 'react'
import { AppShell, PageTitle, type NavTarget } from '../../components/AppShell'
import { ConfirmDialog } from '../../components/ConfirmDialog'
import { StatusBanner } from '../../components/StatusBanner'
import { Badge, Button, Card, ErrorNote, rupees, Stat } from '../../components/ui'
import type { Group, Id, MeetingListItem } from '../../store/types'

function prettyDate(iso: string): string {
  return new Date(`${iso}T00:00:00`).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })
}

export function Home({ group, meetings, problems, busy, error, onStart, onNav, onNotes, onSeal, onPractice, onMessages }: {
  group: Group
  meetings: MeetingListItem[]
  problems: string[]
  busy: boolean
  error: string | null
  onStart: (startNew: boolean) => void
  onNav: (target: NavTarget) => void
  onNotes: (meetingId: Id) => void
  onSeal: (meetingId: Id) => void
  onPractice: () => void
  onMessages: () => void
}) {
  const [confirmNew, setConfirmNew] = useState(false)
  const open = meetings.find((m) => m.status === 'open' || m.status === 'opening')
  const past = meetings.filter((m) => m.status === 'closed' || m.status === 'sealed')
  const lastSealed = past.find((m) => m.status === 'sealed')
  const savings = group.members.reduce((t, m) => t + m.savings_total, 0)
  const loans = group.members.reduce((t, m) => t + m.loan_principal, 0)
  const noMembers = group.members.length === 0

  function requestStartNew() {
    if (open) setConfirmNew(true)
    else onStart(true)
  }

  return (
    <AppShell groupName={group.name} active="home" onNav={onNav}>
      <PageTitle
        title={group.name}
        subtitle={`Bachat ${rupees(group.savings_per_meeting)} har meeting · Byaaj ${group.interest_rate_percent_per_month}% mahina`}
      />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Sadasya" value={group.members.length} icon={Users} />
        <Stat label="Kul bachat" value={rupees(savings)} icon={PiggyBank} tone="amber" />
        <Stat label="Baaki loan" value={rupees(loans)} icon={Landmark} tone="sky" />
        <Stat label="Khaata (dene ke liye)" value={rupees(group.khata.available)} icon={Vault} tone="violet" />
      </div>

      <StatusBanner messages={problems} />
      <ErrorNote>{error}</ErrorNote>

      {noMembers ? (
        <Card className="flex flex-col items-center gap-4 py-10 text-center animate-pop">
          <span className="flex size-16 items-center justify-center rounded-2xl bg-sage text-primary">
            <UserPlus className="size-8" aria-hidden />
          </span>
          <h2 className="text-[1.375rem] font-semibold text-ink">Pehle sadasya jodiye</h2>
          <p className="max-w-md text-[1rem] text-ink-soft">
            Samooh ki har didi ka naam aur unki shuruaati bachat aur loan likhiye. Phir meeting shuru kar sakte hain.
          </p>
          <Button icon={UserPlus} onClick={() => onNav('members')}>Sadasya jodiye</Button>
        </Card>
      ) : (
        <div className="animate-pop space-y-4 rounded-[1.25rem] bg-primary p-6 text-surface shadow-[var(--shadow-card)] sm:p-7">
          {open ? (
            <>
              <span className="inline-flex items-center gap-1.5 rounded-full bg-turmeric px-3 py-1 text-[0.875rem] font-semibold text-ink">
                {open.status === 'opening' ? '● Padadhikari ke angoothe ka intezaar' : '● Meeting chal rahi hai'}
              </span>
              <h2 className="text-[1.75rem] font-bold leading-tight">
                Baithak {open.number} · {prettyDate(open.date)}
              </h2>
              <p className="text-[1.0625rem] text-sage">
                {open.members_paid} didi ne jama kiya · <b className="tabular-nums text-surface">{rupees(open.confirmed_total)}</b> pakka
              </p>
              <div className="flex flex-wrap gap-3 pt-1">
                <Button kind="accent" icon={Play} className="min-h-[3.5rem] px-6 text-[1.125rem]" disabled={busy} onClick={() => onStart(false)}>
                  {busy ? 'Khul raha hai…' : 'Meeting jaari rakhein'}
                </Button>
                <Button kind="secondary" icon={Plus} disabled={busy} onClick={requestStartNew}>Nayi meeting</Button>
                <Button kind="secondary" icon={FileText} disabled={busy} onClick={() => onNotes(open.id)}>Notes</Button>
              </div>
            </>
          ) : (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="rounded-full bg-primary-deep px-3 py-1 text-[0.875rem] font-semibold text-sage">
                  Agli baithak
                </span>
                {lastSealed && (
                  <span className="inline-flex items-center gap-1.5 rounded-full bg-primary-deep px-3 py-1 text-[0.875rem] font-medium text-sage">
                    <Stamp className="size-4" aria-hidden />
                    Aakhri muhar: Baithak {lastSealed.number} ({prettyDate(lastSealed.date)})
                  </span>
                )}
              </div>
              <h2 className="text-[1.75rem] font-bold leading-tight">Aaj ki meeting</h2>
              <p className="text-[1.0625rem] text-sage">
                Shuru karne par mic ki ijaazat maangi jaayegi, taaki app aapki awaaz sun sake.
              </p>
              <Button kind="accent" icon={Mic} className="min-h-[3.75rem] w-full text-[1.1875rem] sm:w-auto sm:px-7" disabled={busy} onClick={() => onStart(false)}>
                {busy ? 'Shuru ho raha hai…' : 'Meeting shuru kariye'}
              </Button>
            </>
          )}
        </div>
      )}

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <Tile icon={PlayCircle} title="Abhyaas meeting" note="Seekhne ke liye: kuch bhi bahi mein nahi jaata"
          disabled={noMembers} onClick={onPractice} />
        <Tile icon={MessageCircle} title="Raseed aur sandesh" note="Har “haan” ke baad raseed apne aap jaati hai"
          onClick={onMessages} />
      </div>

      <section className="space-y-3">
        <h2 className="flex items-center gap-2 text-[1.25rem] font-semibold text-ink">
          <History className="size-5 text-primary" aria-hidden />
          Pichhli meetings
        </h2>
        {past.length === 0 ? (
          <Card className="text-[1rem] text-ink-soft">Abhi koi meeting band nahi hui.</Card>
        ) : (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {past.map((m) => {
              const counted = m.counted_cash !== null
              const matched = counted && m.counted_cash === m.expected_cash
              return (
                <Card key={m.id} className="flex items-start justify-between gap-3 animate-fade-up">
                  <div className="min-w-0">
                    <p className="text-[1.0625rem] font-semibold text-ink">
                      Baithak {m.number} · {prettyDate(m.date)}
                    </p>
                    <p className="mt-0.5 text-[0.9375rem] tabular-nums text-ink-soft">
                      {m.members_paid} didi · {rupees(m.confirmed_total)} jama
                    </p>
                  </div>
                  <div className="flex shrink-0 flex-col items-end gap-2">
                    {matched ? (
                      <Badge tone="green"><CircleCheck className="size-4" aria-hidden /> Hisaab mila</Badge>
                    ) : counted ? (
                      <Badge tone="amber">
                        <TriangleAlert className="size-4" aria-hidden /> Antar {rupees(Math.abs((m.expected_cash ?? 0) - (m.counted_cash ?? 0)))}
                      </Badge>
                    ) : (
                      <Badge>Ginti nahi hui</Badge>
                    )}
                    {m.status === 'sealed' ? (
                      <Badge tone={m.verified ? 'green' : 'amber'}>
                        <Stamp className="size-4" aria-hidden /> Muhar lagi{m.verified ? '' : ' · do se khuli'}
                      </Badge>
                    ) : (
                      <Button kind="secondary" icon={Stamp} className="min-h-11 px-3 py-1.5 text-[0.9375rem]" onClick={() => onSeal(m.id)}>
                        Muhar lagaiye
                      </Button>
                    )}
                    <Button kind="ghost" icon={FileText} className="min-h-10 px-3 py-1 text-[0.9375rem]" onClick={() => onNotes(m.id)}>
                      Notes
                    </Button>
                  </div>
                </Card>
              )
            })}
          </div>
        )}
      </section>

      <ConfirmDialog
        open={confirmNew}
        title="Nayi meeting shuru karein?"
        message="Chalu meeting band karke nayi meeting shuru hogi. Adhoori entries gini nahi jaayengi."
        confirmLabel="Haan, nayi meeting"
        cancelLabel="Rehne dijiye"
        onConfirm={() => { setConfirmNew(false); onStart(true) }}
        onCancel={() => setConfirmNew(false)}
      />
    </AppShell>
  )
}

function Tile({ icon: Icon, title, note, onClick, disabled = false }: {
  icon: typeof Mic
  title: string
  note: string
  onClick: () => void
  disabled?: boolean
}) {
  return (
    <button type="button" onClick={onClick} disabled={disabled}
      className="flex min-h-[4.5rem] items-center gap-3.5 rounded-2xl border border-line bg-surface px-4 py-3 text-left shadow-[var(--shadow-card)] transition hover:border-primary/40 hover:bg-sage/25 disabled:cursor-not-allowed disabled:opacity-50">
      <span className="flex size-11 shrink-0 items-center justify-center rounded-xl bg-sage text-primary">
        <Icon className="size-6" aria-hidden />
      </span>
      <span className="min-w-0">
        <span className="block text-[1.0625rem] font-semibold text-ink">{title}</span>
        <span className="block text-[0.875rem] text-ink-soft">{note}</span>
      </span>
    </button>
  )
}
