import { Calculator, FileText, HandCoins, ListChecks, Mic, Sparkles, TriangleAlert, UserCheck, Wallet } from 'lucide-react'
import { RecordingBanner } from '../../components/RecordingBanner'
import type { ReactNode } from 'react'
import type { Group, Id, MemberStatus, Summary } from '../../store/types'
import { AppShell, PageTitle, type NavTarget } from '../../components/AppShell'
import { MemberTile } from '../../components/MemberTile'
import { StatusBanner } from '../../components/StatusBanner'
import { Button, Card, rupees } from '../../components/ui'

/** Tap a member to start her turn. Green = saved, yellow = needs a recheck. */
export function MemberGrid({ group, summary, recheck, problems, demoHelper, onToggleDemoHelper, onPick, onAttendance, onClose, onNav,
  recording, canRecord, onToggleRecording, onTagSpeaker, onNotes, proposals, onMore, attention = 0 }: {
  group: Group
  summary: Summary | null
  recheck: Set<Id>
  problems: string[]
  demoHelper: boolean
  onToggleDemoHelper: () => void
  onPick: (memberId: Id) => void
  onAttendance: () => void
  onClose: () => void
  onNav: (target: NavTarget) => void
  recording: { state: 'off' | 'listening' | 'paused' | 'error'; interim: string; lastSaved: string | null; speaker: string | null; error?: string }
  canRecord: boolean
  onToggleRecording: () => void
  onTagSpeaker: (memberId: Id) => void
  onNotes: () => void
  proposals?: ReactNode   // requests waiting for the office bearers' fingerprints
  onMore?: (to: 'agenda' | 'requests' | 'money' | 'attention') => void
  attention?: number      // refused events on this group phone
}) {
  const isRecording = recording.state !== 'off'
  const statusOf = (id: Id): MemberStatus => {
    const s = (summary?.members.find((m) => m.member_id === id)?.status ?? 'waiting') as MemberStatus
    return recheck.has(id) && s !== 'confirmed' ? 'recheck' : s
  }
  const present = group.members.filter((m) => statusOf(m.id) !== 'absent')
  const absent = group.members.filter((m) => statusOf(m.id) === 'absent')
  const done = present.filter((m) => statusOf(m.id) === 'confirmed').length
  const pct = present.length ? Math.round((done / present.length) * 100) : 0

  return (
    <AppShell groupName={group.name} active="home" onNav={onNav}>
      <PageTitle title="Kiski baari hai?" subtitle={summary ? `Baithak ${summary.meeting.number} · ${summary.meeting.date}${summary.meeting.verified ? '' : ' · do se khuli'}` : undefined}
        actions={<Button kind="secondary" icon={UserCheck} onClick={onAttendance}>Haazri</Button>} />
      {onMore && (
        <div className="mb-4 flex flex-wrap gap-2">
          <Button kind="secondary" icon={ListChecks} onClick={() => onMore('agenda')}>Agenda</Button>
          <Button kind="secondary" icon={HandCoins} onClick={() => onMore('requests')}>Loan / nikaasi</Button>
          <Button kind="secondary" icon={Wallet} onClick={() => onMore('money')}>Samooh ka paisa</Button>
          {attention > 0 && <Button kind="danger" icon={TriangleAlert} onClick={() => onMore('attention')}>Dhyaan dijiye ({attention})</Button>}
        </div>
      )}

      <Card className="grid gap-4 sm:grid-cols-[1fr_auto] sm:items-center">
        <div>
          <div className="mb-2 flex justify-between text-stone-600">
            <span className="font-medium">{done} / {present.length} didi ho gayi</span>
            <span className="tabular-nums">{pct}%</span>
          </div>
          <div className="h-3 overflow-hidden rounded-full bg-stone-100">
            <div className="h-full rounded-full bg-gradient-to-r from-emerald-500 to-teal-500 transition-all duration-700" style={{ width: `${pct}%` }} />
          </div>
        </div>
        <div className="sm:text-right">
          <p className="text-sm text-stone-500">Aaj ka pakka jama</p>
          <p className="text-3xl font-black tabular-nums text-emerald-800">{rupees(summary?.expected_cash)}</p>
        </div>
      </Card>

      <StatusBanner messages={problems} />
      {isRecording && (
        <RecordingBanner state={recording.state as 'listening' | 'paused' | 'error'} interim={recording.interim}
          lastSaved={recording.lastSaved} speaker={recording.speaker} error={recording.error} onStop={onToggleRecording} />
      )}
      {isRecording && <p className="text-stone-500">Recording ke dauraan tile dabane se pata chalta hai kaun bol rahi hai. Kisi ki baari shuru karne ke liye pehle recording band kijiye.</p>}

      {proposals}

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {present.map((m) => (
          <MemberTile key={m.id} member={m} status={statusOf(m.id)}
            onClick={isRecording ? () => onTagSpeaker(m.id) : () => onPick(m.id)} />
        ))}
      </div>

      {absent.length > 0 && (
        <details className="rounded-2xl bg-white/60 p-3 text-stone-500 ring-1 ring-stone-200">
          <summary className="cursor-pointer font-medium">Nahi aayi ({absent.length}): der se aayi ho to naam dabaiye</summary>
          <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
            {absent.map((m) => <MemberTile key={m.id} member={m} status="absent" showBalances={false}
              onClick={isRecording ? undefined : () => onPick(m.id)} />)}
          </div>
        </details>
      )}

      <div className="flex flex-col gap-3 sm:flex-row">
        <Button kind="accent" icon={Calculator} className="flex-1 py-5 text-xl" onClick={onClose}>Meeting band karein · nakad giniye</Button>
        <Button kind={isRecording ? 'no' : 'secondary'} icon={Mic} disabled={!canRecord && !isRecording} onClick={onToggleRecording}>
          <span lang="hi">{isRecording ? 'रिकॉर्डिंग बंद करें' : 'बातचीत रिकॉर्ड करें'}</span>
        </Button>
        <Button kind="secondary" icon={FileText} onClick={onNotes}>Baithak ke notes</Button>
        <Button kind={demoHelper ? 'primary' : 'secondary'} icon={Sparkles} onClick={onToggleDemoHelper}>
          {demoHelper ? 'Demo helper: on' : 'Bina mic ke (demo)'}
        </Button>
      </div>
    </AppShell>
  )
}
