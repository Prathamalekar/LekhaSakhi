import { CircleCheck, FileText, History, Vault, Landmark, Mic, PiggyBank, Play, Plus, Stamp, TriangleAlert, UserPlus, Users } from 'lucide-react'
import type { Group, Id, MeetingListItem } from '../../store/types'
import { AppShell, PageTitle, type NavTarget } from '../../components/AppShell'
import { StatusBanner } from '../../components/StatusBanner'
import { Badge, Button, Card, ErrorNote, rupees, Stat } from '../../components/ui'

function prettyDate(iso: string): string {
  return new Date(`${iso}T00:00:00`).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })
}

/** The dashboard: group totals, the open meeting (resume or start a new one), and past meetings. */
export function Home({ group, meetings, problems, busy, error, onStart, onNav, onNotes, onSeal }: {
  group: Group
  meetings: MeetingListItem[]
  problems: string[]
  busy: boolean
  error: string | null
  onStart: (startNew: boolean) => void
  onNav: (target: NavTarget) => void
  onNotes: (meetingId: Id) => void
  onSeal: (meetingId: Id) => void
}) {
  const open = meetings.find((m) => m.status === 'open' || m.status === 'opening')
  const past = meetings.filter((m) => m.status === 'closed' || m.status === 'sealed')
  const savings = group.members.reduce((t, m) => t + m.savings_total, 0)
  const loans = group.members.reduce((t, m) => t + m.loan_principal, 0)
  const noMembers = group.members.length === 0

  function startNew() {
    if (!open || window.confirm('Chalu meeting band karke nayi meeting shuru karein? Adhoori entries gini nahi jaayengi.')) onStart(true)
  }

  return (
    <AppShell groupName={group.name} active="home" onNav={onNav}>
      <PageTitle title={group.name}
        subtitle={`Bachat ${rupees(group.savings_per_meeting)} har meeting · Byaaj ${group.interest_rate_percent_per_month}% mahina`} />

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
          <span className="flex size-16 items-center justify-center rounded-full bg-emerald-100 text-emerald-700"><UserPlus className="size-8" aria-hidden /></span>
          <h2 className="text-2xl font-bold">Pehle sadasya jodiye</h2>
          <p className="max-w-md text-lg text-stone-600">Samooh ki har didi ka naam aur unki shuruaati bachat aur loan likhiye. Phir meeting shuru kar sakte hain.</p>
          <Button icon={UserPlus} onClick={() => onNav('members')}>Sadasya jodiye</Button>
        </Card>
      ) : (
        <div className="relative animate-pop overflow-hidden rounded-3xl bg-gradient-to-br from-emerald-700 via-emerald-800 to-teal-900 p-6 text-white shadow-xl sm:p-8">
          <div className="pointer-events-none absolute -right-16 -top-16 size-64 rounded-full bg-white/10" />
          <div className="pointer-events-none absolute -bottom-24 right-24 size-56 rounded-full bg-amber-400/20" />
          <div className="relative space-y-4">
            {open ? (
              <>
                <Badge tone="amber">{open.status === 'opening' ? '● Padadhikari ke angoothe ka intezaar' : '● Meeting chal rahi hai'}</Badge>
                <h2 className="text-3xl font-bold">Baithak {open.number} · {prettyDate(open.date)}</h2>
                <p className="text-lg text-emerald-50">{open.members_paid} didi ne jama kiya · {rupees(open.confirmed_total)} pakka</p>
                <div className="flex flex-wrap gap-3">
                  <Button kind="accent" icon={Play} className="py-4 text-xl" disabled={busy} onClick={() => onStart(false)}>
                    {busy ? 'Khul raha hai…' : 'Meeting jaari rakhein'}
                  </Button>
                  <Button kind="secondary" icon={Plus} disabled={busy} onClick={startNew}>Nayi meeting</Button>
                  <Button kind="secondary" icon={FileText} disabled={busy} onClick={() => onNotes(open.id)}>Notes</Button>
                </div>
              </>
            ) : (
              <>
                <h2 className="text-3xl font-bold">Aaj ki meeting</h2>
                <p className="text-lg text-emerald-50">Shuru karne par mic ki ijaazat maangi jaayegi, taaki app aapki awaaz sun sake.</p>
                <Button kind="accent" icon={Mic} className="py-4 text-xl" disabled={busy} onClick={() => onStart(false)}>
                  {busy ? 'Shuru ho raha hai…' : 'Nayi meeting shuru karein'}
                </Button>
              </>
            )}
          </div>
        </div>
      )}

      <section className="space-y-3">
        <h2 className="flex items-center gap-2 text-xl font-bold text-stone-800"><History className="size-5" aria-hidden /> Pichhli meetings</h2>
        {past.length === 0 ? (
          <Card className="text-stone-500">Abhi koi meeting band nahi hui.</Card>
        ) : (
          <div className="grid gap-3 sm:grid-cols-2">
            {past.map((m) => {
              const counted = m.counted_cash !== null
              const matched = counted && m.counted_cash === m.expected_cash
              return (
                <Card key={m.id} className="flex items-center justify-between gap-3 animate-fade-up">
                  <div>
                    <p className="font-semibold text-stone-900">Baithak {m.number} · {prettyDate(m.date)}</p>
                    <p className="text-sm text-stone-500">{m.members_paid} didi · {rupees(m.confirmed_total)} jama</p>
                  </div>
                  <div className="flex flex-col items-end gap-2">
                  {matched ? <Badge tone="green"><CircleCheck className="size-4" aria-hidden /> Hisaab mila</Badge>
                    : counted ? <Badge tone="amber"><TriangleAlert className="size-4" aria-hidden /> Antar {rupees(Math.abs((m.expected_cash ?? 0) - (m.counted_cash ?? 0)))}</Badge>
                    : <Badge>Ginti nahi hui</Badge>}
                  {m.status === 'sealed'
                    ? <Badge tone={m.verified ? 'green' : 'amber'}><Stamp className="size-4" aria-hidden /> Muhar lagi{m.verified ? '' : ' · do se khuli'}</Badge>
                    : <Button kind="secondary" icon={Stamp} className="px-3 py-1.5 text-base" onClick={() => onSeal(m.id)}>Muhar lagaiye</Button>}
                  <Button kind="ghost" icon={FileText} className="px-3 py-1.5 text-base" onClick={() => onNotes(m.id)}>Notes</Button>
                  </div>
                </Card>
              )
            })}
          </div>
        )}
      </section>
    </AppShell>
  )
}
