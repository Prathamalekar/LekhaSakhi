// Shows the screen for where the meeting is: Home -> Attendance -> Member grid -> Turn -> back to grid.
// The server is the source of truth: "Meeting shuru karein" resumes an open meeting after a reload.
import { useCallback, useEffect, useMemo, useState } from 'react'
import { api, ApiError } from './api/client'
import type { CashCount, Group, Line, Meeting, Phrases, Summary } from './api/types'
import type { Outcome } from './flow/states'
import { phrase } from './flow/machine'
import { Attendance } from './screens/Attendance'
import { Home } from './screens/Home'
import { Ledger } from './screens/Ledger'
import { MemberGrid } from './screens/MemberGrid'
import { Settings } from './screens/Settings'
import { Summary as SummaryScreen } from './screens/Summary'
import { Turn } from './screens/Turn'
import { createBrowserListener } from './voice/browserListener'
import { canListen, initialCapabilities, problems, requestMic, type Capabilities } from './voice/capabilities'
import { unlockAudio } from './voice/chime'
import { createBrowserSpeaker } from './voice/speaker'

type Screen = 'home' | 'attendance' | 'grid' | 'turn' | 'summary' | 'ledger' | 'settings'

const speaker = createBrowserSpeaker()
const browserListener = createBrowserListener('hi-IN')

function message(err: unknown): string {
  return err instanceof ApiError ? err.show : 'Kuch gadbad hui. Dobara koshish kijiye.'
}

export default function App() {
  const [screen, setScreen] = useState<Screen>('home')
  const [backTo, setBackTo] = useState<Screen>('home')
  const [caps, setCaps] = useState<Capabilities>(initialCapabilities)
  const [phrases, setPhrases] = useState<Phrases>({})
  const [group, setGroup] = useState<Group | null>(null)
  const [meeting, setMeeting] = useState<Meeting | null>(null)
  const [summary, setSummary] = useState<Summary | null>(null)
  const [memberId, setMemberId] = useState<number | null>(null)
  const [recheck, setRecheck] = useState<Set<number>>(new Set())
  const [demoHelper, setDemoHelper] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [banner, setBanner] = useState<Line | null>(null)

  useEffect(() => {
    Promise.all([api.phrases(), api.group()])
      .then(([p, g]) => { setPhrases(p); setGroup(g) })
      .catch((err) => setError(message(err)))
  }, [])

  const listener = useMemo(() => (canListen(caps) ? browserListener : null), [caps])

  const refresh = useCallback(async (meetingId: number) => {
    const [g, s] = await Promise.all([api.group(), api.summary(meetingId)])
    setGroup(g)
    setSummary(s)
  }, [])

  async function start() {
    setBusy(true)
    setError(null)
    unlockAudio()                       // this tap allows sound for the rest of the meeting
    try {
      const mic = caps.recognition && caps.secure ? await requestMic() : 'denied'
      await speaker.init()
      setCaps((c) => ({ ...c, mic, hindiVoice: speaker.voiceName() }))
      const m = await api.startMeeting()
      setMeeting(m)
      await refresh(m.id)
      if (m.resumed && m.present_member_ids.length) {
        setScreen('grid')
      } else {
        const line = phrase(phrases, 'start_meeting')
        setBanner(line)
        setScreen('attendance')
        void speaker.speak(line)        // nothing is listening on this screen: taps only
      }
    } catch (err) {
      setError(message(err))
    } finally {
      setBusy(false)
    }
  }

  async function saveAttendance(ids: number[]) {
    if (!meeting) return
    setBusy(true)
    speaker.cancel()
    try {
      await api.setAttendance(meeting.id, ids)
      setMeeting({ ...meeting, present_member_ids: ids })
      await refresh(meeting.id)
      setScreen('grid')
    } catch (err) {
      setError(message(err))
    } finally {
      setBusy(false)
    }
  }

  async function reset() {
    if (!window.confirm('Saara demo data mita kar shuru se? (Reset demo)')) return
    setBusy(true)
    try {
      setGroup(await api.resetDemo())
      setMeeting(null)
      setSummary(null)
      setRecheck(new Set())
      setScreen('home')
    } catch (err) {
      setError(message(err))
    } finally {
      setBusy(false)
    }
  }

  const finishTurn = useCallback((outcome: Outcome) => {
    const id = memberId
    setRecheck((prev) => {
      const next = new Set(prev)
      if (id !== null && outcome === 'recheck') next.add(id)
      if (id !== null && outcome === 'saved') next.delete(id)
      return next
    })
    setScreen('grid')
    setMemberId(null)
    if (meeting) void refresh(meeting.id).catch((err) => setError(message(err)))
  }, [memberId, meeting, refresh])

  function open(target: Screen) {
    setBackTo(screen)
    setScreen(target)
  }

  async function closeMeeting() {
    if (!meeting) return
    try {
      await refresh(meeting.id)      // fresh totals before the treasurer counts
      setScreen('summary')
    } catch (err) {
      setError(message(err))
    }
  }

  function counted(result: CashCount) {
    if (!meeting) return
    if (result.matches) setMeeting({ ...meeting, status: 'closed' })
    else setRecheck((prev) => new Set([...prev, ...result.recheck_member_ids]))
    void refresh(meeting.id).catch((err) => setError(message(err)))
  }

  function goHome() {
    setMeeting(null)
    setSummary(null)
    setRecheck(new Set())
    setScreen('home')
  }

  const issues = problems(caps)
  const member = group?.members.find((m) => m.id === memberId) ?? null

  if (screen === 'attendance' && group && meeting) {
    return (
      <Attendance members={group.members} initial={meeting.present_member_ids} line={banner}
        busy={busy} onDone={saveAttendance} />
    )
  }
  if (screen === 'grid' && group && meeting) {
    return (
      <MemberGrid group={group} summary={summary} recheck={recheck} problems={issues}
        demoHelper={demoHelper} onToggleDemoHelper={() => setDemoHelper((d) => !d)}
        onPick={(id) => { setMemberId(id); setScreen('turn') }}
        onAttendance={() => { setBanner(phrase(phrases, 'start_meeting')); setScreen('attendance') }}
        onClose={closeMeeting} onLedger={() => open('ledger')} onSettings={() => open('settings')} />
    )
  }
  if (screen === 'summary' && group && summary) {
    return (
      <SummaryScreen summary={summary} group={group} listener={listener} speaker={speaker} demoHelper={demoHelper}
        onCounted={counted} onBack={() => setScreen('grid')} onLedger={() => open('ledger')} onHome={goHome} />
    )
  }
  if (screen === 'ledger' && group) {
    return <Ledger group={group} summary={summary} onBack={() => setScreen(backTo)} />
  }
  if (screen === 'settings') {
    return <Settings caps={caps} onBack={() => setScreen(backTo)} onReset={reset} />
  }
  if (screen === 'turn' && meeting && member && group) {
    return (
      <Turn key={member.id} meetingId={meeting.id} member={member} phrases={phrases} listener={listener}
        speaker={speaker} usualSavings={group.savings_per_meeting} demoHelper={demoHelper} onFinish={finishTurn} />
    )
  }
  return (
    <Home groupName={group?.name ?? ''} problems={issues} busy={busy || !group} error={error}
      onStart={start} onReset={reset} onSettings={() => open('settings')} />
  )
}
