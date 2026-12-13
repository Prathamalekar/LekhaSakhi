// MemberGrid during a meeting (section 2 & section 5): side tabs hidden,
// BottomBar shows Home (back) · [Centre Mic] · Nakad giniye (next).
import { Calculator, FileText, HandCoins, ListChecks, Mic, Sparkles, TriangleAlert, UserCheck, Wallet } from 'lucide-react'
import type { ReactNode } from 'react'
import { AppShell, PageTitle, type NavTarget } from '../../components/AppShell'
import { MemberTile } from '../../components/MemberTile'
import { RecordingBanner } from '../../components/RecordingBanner'
import { StatusBanner } from '../../components/StatusBanner'
import { Button, Card, rupees } from '../../components/ui'
import type { Group, Id, MemberStatus, Summary } from '../../store/types'
import { t as tt } from '../../i18n'

export function MemberGrid({
  group,
  summary,
  recheck,
  problems,
  demoHelper,
  onToggleDemoHelper,
  onPick,
  onAttendance,
  onClose,
  onNav,
  recording,
  canRecord,
  onToggleRecording,
  onTagSpeaker,
  onNotes,
  proposals,
  onMore,
  attention = 0,
}: {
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
  proposals?: ReactNode
  onMore?: (to: 'agenda' | 'requests' | 'money' | 'attention') => void
  attention?: number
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
    <AppShell
      groupName={group.name}
      meetingBar={{
        back: { label: tt('Home'), onClick: () => onNav('home') },
        next: { label: tt('Nakad giniye'), icon: Calculator, onClick: onClose },
      }}
    >
      <PageTitle
        title={tt('Kiski baari hai?')}
        subtitle={
          summary
            ? tt('Baithak {0} · {1}{2}', summary.meeting.number, summary.meeting.date, summary.meeting.verified ? '' : ' · do se khuli')
            : undefined
        }
        actions={<Button kind="secondary" icon={UserCheck} onClick={onAttendance}>{tt('Haazri')}</Button>}
      />

      {onMore && (
        <div className="flex flex-wrap gap-2">
          <Button kind="secondary" icon={ListChecks} onClick={() => onMore('agenda')}>{tt('Agenda')}</Button>
          <Button kind="secondary" icon={HandCoins} onClick={() => onMore('requests')}>{tt('Loan / nikaasi')}</Button>
          <Button kind="secondary" icon={Wallet} onClick={() => onMore('money')}>{tt('Samooh ka paisa')}</Button>
          {attention > 0 && (
            <Button kind="danger" icon={TriangleAlert} onClick={() => onMore('attention')}>
              {tt('Dhyaan dijiye (')}{attention})
            </Button>
          )}
        </div>
      )}

      <Card className="grid grid-cols-1 gap-4 sm:grid-cols-[1fr_auto] sm:items-center">
        <div>
          <div className="mb-2 flex justify-between text-[1rem] text-ink-soft">
            <span className="font-semibold text-ink">{done} / {present.length} {tt('didi ho gayi')}</span>
            <span className="font-semibold tabular-nums text-primary">{pct}%</span>
          </div>
          <div className="h-3.5 overflow-hidden rounded-full border border-line bg-ivory" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
            <div className="h-full rounded-full bg-primary transition-all duration-300" style={{ width: `${pct}%` }} />
          </div>
        </div>
        <div className="sm:text-right">
          <p className="text-[0.875rem] font-medium text-ink-soft">{tt('Is baithak ka pakka jama')}</p>
          <p className="text-[2rem] font-bold leading-tight tabular-nums text-in">
            {rupees(summary ? summary.members.reduce((sum, m) => sum + m.savings + m.repayment + m.fine, 0) : null)}
          </p>
        </div>
      </Card>

      <StatusBanner messages={problems} />

      {isRecording && (
        <RecordingBanner
          state={recording.state as 'listening' | 'paused' | 'error'}
          interim={recording.interim}
          lastSaved={recording.lastSaved}
          speaker={recording.speaker}
          error={recording.error}
          onStop={onToggleRecording}
        />
      )}
      {isRecording && (
        <p className="text-[0.9375rem] text-ink-soft">
          {tt('Recording ke dauraan tile dabane se pata chalta hai kaun bol rahi hai. Kisi ki baari shuru karne ke liye pehle recording band kijiye.')}
        </p>
      )}

      {proposals}

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {present.map((m) => (
          <MemberTile
            key={m.id}
            member={m}
            status={statusOf(m.id)}
            onClick={isRecording ? () => onTagSpeaker(m.id) : () => onPick(m.id)}
          />
        ))}
      </div>

      {absent.length > 0 && (
        <details className="rounded-2xl border border-line bg-surface p-4 text-ink-soft">
          <summary className="cursor-pointer text-[1rem] font-semibold text-ink">
            {tt('Nahi aayi (')}{absent.length}{tt('): der se aayi ho to naam dabaiye')}
          </summary>
          <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
            {absent.map((m) => (
              <MemberTile
                key={m.id}
                member={m}
                status="absent"
                showBalances={false}
                onClick={isRecording ? undefined : () => onPick(m.id)}
              />
            ))}
          </div>
        </details>
      )}

      <div className="flex flex-col gap-2.5 sm:flex-row sm:flex-wrap">
        <Button kind="accent" icon={Calculator} className="flex-1 text-[1.125rem]" onClick={onClose}>
          {tt('Meeting band karein · nakad giniye')}
        </Button>
        <Button kind={isRecording ? 'no' : 'secondary'} icon={Mic} disabled={!canRecord && !isRecording} onClick={onToggleRecording}>
          <span>{isRecording ? tt('Recording band karein') : tt('Baatcheet record karein')}</span>
        </Button>
        <Button kind="secondary" icon={FileText} onClick={onNotes}>{tt('Baithak ke notes')}</Button>
        <Button kind={demoHelper ? 'primary' : 'secondary'} icon={Sparkles} onClick={onToggleDemoHelper}>
          {demoHelper ? tt('Demo helper: on') : tt('Bina mic ke (demo)')}
        </Button>
      </div>
    </AppShell>
  )
}
