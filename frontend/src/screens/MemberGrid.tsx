import type { Group, MemberStatus, Summary } from '../api/types'
import { MemberTile } from '../components/MemberTile'
import { StatusBanner } from '../components/StatusBanner'
import { Button, rupees } from '../components/ui'

/** Tap a member to start her turn. Green = saved, yellow = needs a recheck. */
export function MemberGrid({ group, summary, recheck, problems, demoHelper, onToggleDemoHelper, onPick, onAttendance,
  onClose, onLedger, onSettings }: {
  group: Group
  summary: Summary | null
  recheck: Set<number>
  problems: string[]
  demoHelper: boolean
  onToggleDemoHelper: () => void
  onPick: (memberId: number) => void
  onAttendance: () => void
  onClose: () => void
  onLedger: () => void
  onSettings: () => void
}) {
  const statusOf = (id: number): MemberStatus => {
    const s = summary?.members.find((m) => m.member_id === id)?.status ?? 'waiting'
    return recheck.has(id) && s !== 'confirmed' ? 'recheck' : s
  }
  const present = group.members.filter((m) => statusOf(m.id) !== 'absent')
  const absent = group.members.filter((m) => statusOf(m.id) === 'absent')
  const done = present.filter((m) => statusOf(m.id) === 'confirmed').length
  // A member with a confirmed entry today can't start a second turn: that would count her money twice.
  const saved = (id: number) => {
    const s = summary?.members.find((m) => m.member_id === id)
    return Boolean(s && s.savings + s.repayment + s.fine > 0)
  }

  return (
    <div className="mx-auto flex max-w-4xl flex-col gap-5 p-6">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-stone-500">{group.name} · {summary?.meeting.date}</p>
          <h1 className="text-3xl font-bold">Kiski baari hai?</h1>
        </div>
        <div className="text-right">
          <p className="text-stone-500">Aaj ka jama (pakka)</p>
          <p className="text-3xl font-bold tabular-nums">{rupees(summary?.expected_cash)}</p>
        </div>
      </header>
      <StatusBanner messages={problems} />
      <p className="text-lg text-stone-600">{done} / {present.length} ho gaye</p>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
        {present.map((m) => (
          <MemberTile key={m.id} member={m} status={statusOf(m.id)}
            onClick={saved(m.id) ? undefined : () => onPick(m.id)} />
        ))}
      </div>
      {absent.length > 0 && (
        <details className="text-stone-500">
          <summary>Nahi aayi ({absent.length})</summary>
          <div className="mt-2 grid grid-cols-2 gap-3 sm:grid-cols-4">
            {absent.map((m) => <MemberTile key={m.id} member={m} status="absent" showBalances={false} />)}
          </div>
        </details>
      )}
      <Button className="py-5 text-2xl" onClick={onClose}>Meeting band karein · nakad giniye</Button>
      <div className="flex flex-wrap gap-3">
        <Button kind="secondary" onClick={onAttendance}>Haazri badlein</Button>
        <Button kind="secondary" onClick={onLedger}>📒 Ledger</Button>
        <Button kind="secondary" onClick={onSettings}>⚙️ Settings</Button>
        <Button kind="ghost" onClick={onToggleDemoHelper}>
          {demoHelper ? 'Demo helper band karein' : 'Bina mic ke try karein (demo)'}
        </Button>
      </div>
    </div>
  )
}
