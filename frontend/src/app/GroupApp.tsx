// The group's app: the meeting screens, and in the browser the console screens too.
// Shows the screen for where the app is. First run: Setup (create a group or load the demo).
// Then Home -> Quorum (three fingerprints open it) -> Attendance -> Member grid -> Turn -> back to grid
// -> Summary (cash count, closes it) -> Seal (three fingerprints).
// The server is the source of truth: "Meeting jaari rakhein" resumes an open meeting after a reload.
import { LoaderCircle } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { NavTarget } from '../components/AppShell'
import { navFor } from './mode'
import { ProposalsPanel } from '../components/ProposalsPanel'
import { stageOf } from '../flow/approvals'
import { phrase } from '../flow/machine'
import type { Outcome } from '../flow/states'
import { Ledger } from '../screens/console/Ledger'
import { Cutoff } from '../screens/console/Cutoff'
import { QrTransfer } from '../screens/console/QrTransfer'
import { GroupProfile } from '../screens/console/GroupProfile'
import { Members } from '../screens/console/Members'
import { MessagesLog } from '../screens/meeting/MessagesLog'
import { Practice } from '../screens/meeting/Practice'
import { OfficeBearers } from '../screens/console/OfficeBearers'
import { Settings } from '../screens/console/Settings'
import { Setup } from '../screens/console/Setup'
import { Agenda } from '../screens/meeting/Agenda'
import { Attendance } from '../screens/meeting/Attendance'
import { Attention } from '../screens/meeting/Attention'
import { GroupMoney } from '../screens/meeting/GroupMoney'
import { Requests } from '../screens/meeting/Requests'
import { Home } from '../screens/meeting/Home'
import { MemberGrid } from '../screens/meeting/MemberGrid'
import { NotesScreen } from '../screens/meeting/NotesScreen'
import { Quorum } from '../screens/meeting/Quorum'
import { Seal } from '../screens/meeting/Seal'
import { Summary as SummaryScreen } from '../screens/meeting/Summary'
import { Turn } from '../screens/meeting/Turn'
import * as groupAdmin from '../store/console/group'
import * as meetingStore from '../store/meeting'
import type { Alternative, CashCount, Group, GroupIn, Id, Line, Meeting, MeetingListItem, MemberIn, Phrases, Summary, UtteranceKind } from '../store/types'
import { ApiError } from '../store/types'
import { createBrowserListener } from '../voice/browserListener'
import { canListen, initialCapabilities, problems, requestMic, type Capabilities } from '../voice/capabilities'
import { unlockAudio } from '../voice/chime'
import { setAssistant } from '../voice/assistantStore'
import { askSakhi, takeOpening, useSakhiBus } from '../voice/sakhiBus'
import type { Place } from '../flow/route'
import { NameIndex, personOf } from '../voice/parse/names'
import { say } from '../voice/readback'
import { GROUP_PLACES, MEETING_STEPS } from './places'
import { createDiscussionRecorder, type RecorderState } from '../voice/discussionRecorder'
import { createPhoneListener, createSpeaker } from '../store/speech'
import { t as tt } from '../i18n'

type Screen = 'loading' | 'setup' | NavTarget | 'officeBearers' | 'quorum' | 'attendance' | 'grid' | 'turn' | 'summary' | 'seal' | 'notes'
  | 'practice' | 'messages' | 'profile' | 'cutoff' | 'qrTransfer'
  | 'agenda' | 'requests' | 'money' | 'attention'

const speaker = createSpeaker()
const browserListener = createBrowserListener('hi-IN')
const phoneListener = createPhoneListener()      // Android's own recognizer; null in a browser

function message(err: unknown): string {
  return err instanceof ApiError ? err.show : 'Kuch gadbad hui. Dobara koshish kijiye.'
}

/** `console`: the browser, with every screen. `meeting`: the group phone, the meeting screens only. */
export function GroupApp({ mode, phrases }: { mode: 'meeting' | 'console'; phrases: Phrases }) {
  const [screen, setScreen] = useState<Screen>('loading')
  // On the phone its own recognizer listens, so the browser's "no speech recognition" note never shows.
  const [caps, setCaps] = useState<Capabilities>(() => {
    const c = initialCapabilities()
    return phoneListener ? { ...c, recognition: true } : c
  })
  const [group, setGroup] = useState<Group | null>(null)
  const [meetings, setMeetings] = useState<MeetingListItem[]>([])
  const [meeting, setMeeting] = useState<Meeting | null>(null)
  const [summary, setSummary] = useState<Summary | null>(null)
  const [memberId, setMemberId] = useState<Id | null>(null)
  const [recheck, setRecheck] = useState<Set<Id>>(new Set())
  const [demoHelper, setDemoHelper] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [banner, setBanner] = useState<Line | null>(null)
  const [notesFor, setNotesFor] = useState<{ id: Id; fresh: boolean } | null>(null)
  const [sealFor, setSealFor] = useState<Id | null>(null)
  const [proposalsKey, setProposalsKey] = useState(0)      // reload the waiting proposals
  const [attention, setAttention] = useState(0)            // refused events on this group phone

  // ---- Discussion recording (docs/NOTES_ARCHITECTURE.md): text only, never audio ----
  const [rec, setRec] = useState<{ state: RecorderState; interim: string; lastSaved: string | null; error?: string }>(
    { state: 'off', interim: '', lastSaved: null })
  const [speakerTag, setSpeakerTag] = useState<Id | null>(null)
  const [closing, setClosing] = useState<{ active: boolean; saved: string[] }>({ active: false, saved: [] })
  const meetingRef = useRef<Id | null>(null)
  const tagRef = useRef<Id | null>(null)
  const kindRef = useRef<UtteranceKind>('discussion')
  const closingTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  meetingRef.current = meeting?.id ?? null
  tagRef.current = speakerTag

  // Chrome finalises a phrase at every short pause. Collect the pieces and save one line per sentence:
  // flushed after 2.2 s with nothing new, at about 300 characters, or when recording stops.
  const pending = useRef<{ texts: string[]; confidence: number }>({ texts: [], confidence: 1 })
  const flushTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  const flushRef = useRef<() => void>(() => {})
  flushRef.current = () => {
    clearTimeout(flushTimer.current)
    const meetingId = meetingRef.current
    const { texts, confidence } = pending.current
    pending.current = { texts: [], confidence: 1 }
    if (!meetingId || !texts.length) return
    const text = texts.join(' ')
    const kind = kindRef.current
    void meetingStore.addUtterance(meetingId, { kind, text, member_id: kind === 'discussion' ? tagRef.current : null,
      confidence, source: 'browser' })
      .then(() => {
        setRec((r) => ({ ...r, lastSaved: text }))
        if (kind === 'closing_question') setClosing((c) => ({ ...c, saved: [...c.saved, text] }))
      })
      .catch(() => setRec((r) => ({ ...r, error: 'save failed' })))
  }

  const recorder = useMemo(() => createDiscussionRecorder({
    onFinal: (alternatives: Alternative[]) => {
      const top = alternatives[0]
      pending.current.texts.push(top.text)
      pending.current.confidence = Math.min(pending.current.confidence, top.confidence || 1)
      clearTimeout(flushTimer.current)
      if (pending.current.texts.join(' ').length > 300) flushRef.current()
      else flushTimer.current = setTimeout(() => flushRef.current(), 2200)
    },
    onInterim: (interim) => setRec((r) => ({ ...r, interim })),
    onState: (state, error) => setRec((r) => ({ ...r, state, error })),
  }), [])

  const listener = useMemo(() => phoneListener ?? (canListen(caps) ? browserListener : null), [caps])

  /** Load the group (or learn there is none yet) and the meeting list. */
  const loadAll = useCallback(async (): Promise<Group | null> => {
    try {
      const g = await meetingStore.group()
      setGroup(g)
      setMeetings(await meetingStore.meetings())
      return g
    } catch (err) {
      // No group yet, or one made in draft for its CRP with no rules yet: Setup gives it its rules.
      if (err instanceof ApiError && (err.code === 'no_group' || err.code === 'no_bylaws')) {
        setGroup(null)
        setMeetings([])
        return null
      }
      throw err
    }
  }, [])

  useEffect(() => {
    if (window.location.hash === '#ask') askSakhi(false)   // deep link: localhost:8080/#ask
    loadAll()
      .then((g) => setScreen(g ? 'home' : 'setup'))
      .catch((err) => { setError(message(err)); setScreen('setup') })
  }, [loadAll])

  // Back online: Home shows the server's books again, not what the phone knew while offline.
  useEffect(() => {
    if (screen !== 'home') return
    const again = () => { void loadAll().catch(() => undefined) }
    window.addEventListener('online', again)
    return () => window.removeEventListener('online', again)
  }, [screen, loadAll])

  useEffect(() => {
    if (screen !== 'grid' && !(screen === 'summary' && closing.active)) {
      recorder.stop()
      flushRef.current()
    }
  }, [screen, closing.active, recorder])

  // How many of this group phone's events the server refused, shown on the grid ("Dhyaan dijiye").
  useEffect(() => {
    if (screen !== 'grid' && screen !== 'home') return
    let alive = true
    void meetingStore.needsAttention().then((a) => { if (alive) setAttention(a.length) })
    return () => { alive = false }
  }, [screen])

  // The Sakhi button: its mic waits only while recording or a task-mic screen (turn, cash count, notes) is active.
  useEffect(() => {
    setAssistant({
      micBusy: rec.state !== 'off' || closing.active || ['turn', 'summary', 'notes'].includes(screen),
      meetingId: meeting?.id ?? meetings[0]?.id ?? null,
      listener,
      speaker,
      onMoneyChanged: () => {
        setProposalsKey((k) => k + 1)
        void loadAll().catch(() => {})
        if (meeting) void meetingStore.summary(meeting.id).then(setSummary).catch(() => {})
      },
    })
  }, [group, screen, rec.state, closing.active, meeting, meetings, listener, loadAll])

  function toggleRecording() {
    if (rec.state !== 'off') {
      recorder.stop()
      flushRef.current()
      setSpeakerTag(null)
      return
    }
    speaker.cancel()
    browserListener.abort()
    kindRef.current = 'discussion'
    recorder.start()
  }

  /** After the cash check: ask "आज की कोई और बात?" and listen for up to 60 seconds. */
  async function closingQuestion() {
    if (!meeting) return
    recorder.stop()
    browserListener.abort()
    await speaker.speak(phrase(phrases, 'closing_question'))
    if (!listener) return            // no mic: the summary screen offers a text box instead
    kindRef.current = 'closing_question'
    setClosing((c) => ({ ...c, active: true }))
    recorder.start()
    clearTimeout(closingTimer.current)
    closingTimer.current = setTimeout(stopClosing, 60_000)
  }

  function stopClosing() {
    clearTimeout(closingTimer.current)
    recorder.stop()
    flushRef.current()
    kindRef.current = 'discussion'
    setClosing((c) => ({ ...c, active: false }))
  }

  async function typeClosing(text: string) {
    if (!meeting) return
    await meetingStore.addUtterance(meeting.id, { kind: 'closing_question', text, source: 'keypad' })
    setClosing((c) => ({ ...c, saved: [...c.saved, text] }))
  }

  function openNotes(id: Id, fresh: boolean) {
    stopClosing()
    setNotesFor({ id, fresh })
    setScreen('notes')
  }

  const refreshMeeting = useCallback(async (meetingId: Id) => {
    const [g, s] = await Promise.all([meetingStore.group(), meetingStore.summary(meetingId)])
    setGroup(g)
    setSummary(s)
  }, [])

  async function run(task: () => Promise<void>) {
    setBusy(true)
    setError(null)
    try { await task() } catch (err) { setError(message(err)) } finally { setBusy(false) }
  }

  function nav(target: NavTarget) {
    if (!navFor(mode).includes(target)) return     // the group phone has no console screens
    speaker.cancel()
    setError(null)
    if (target === 'home') void run(async () => { await loadAll() })
    if (target === 'ledger') {
      const id = meeting?.id ?? meetings[0]?.id
      if (id) void meetingStore.summary(id).then(setSummary).catch(() => setSummary(null))
      else setSummary(null)
    }
    setScreen(target)
  }
  // Sakhi's "… kholo" for the group's screens.
  const bus = useSakhiBus()
  useEffect(() => {
    takeOpening(GROUP_PLACES, bus.opening, (o) => {
      if (MEETING_STEPS.includes(o.place) || o.place === 'meeting') {
        setStep({ place: o.place, said: o.said ?? '', n: o.n, started: false })
        return
      }
      const to: NavTarget = o.place === 'members' || o.place === 'ledger' || o.place === 'settings' ? o.place : 'home'
      nav(navFor(mode).includes(to) ? to : 'home')
    })
    // Once for each place Sakhi asks for.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [bus.opening])


  // Sakhi does a meeting step from one sentence, in the meeting's own order: the meeting opens
  // (three thumbs, if it is new), the haazri is taken, then the step she asked for. Her sentence goes
  // to that step's screen, which reads it back; nothing is kept before her "haan".
  const [step, setStep] = useState<{ place: Place; said: string; n: number; started: boolean } | null>(null)
  const [said, setSaid] = useState<{ place: Place; text?: string; n: number } | null>(null)
  useEffect(() => {
    if (!step || !group || busy || screen === 'loading' || screen === 'setup') return
    const timer = setTimeout(() => advance(step, group), 0)
    return () => clearTimeout(timer)
    // the step moves on as the meeting does
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [step, group, busy, screen, meeting])

  function advance(step: { place: Place; said: string; n: number; started: boolean }, group: Group) {
    if (meeting?.status !== 'open') {
      if (step.started) {                      // the quorum screen is up: the thumbs come first
        if (screen === 'home') setStep(null)   // it could not start (the reason is on screen)
        return
      }
      setStep({ ...step, started: true })
      start(false)                              // resumes today's open meeting, or opens a new one
      return
    }
    const deliver = () => { setSaid({ place: step.place, text: step.said, n: step.n }); setStep(null) }
    if (step.place === 'attendance') {
      if (screen !== 'attendance') { setBanner(null); setScreen('attendance') }
      deliver()
      return
    }
    if (!meeting.present_member_ids?.length) {    // the haazri first; this step waits for it
      if (screen !== 'attendance') toAttendance()
      return
    }
    if (screen === 'attendance' || screen === 'turn' || screen === 'summary') return
    if (step.place === 'meeting') { setStep(null); setScreen('grid'); return }
    if (step.place === 'meeting_loan') { deliver(); setScreen('requests'); return }
    if (step.place === 'group_money') { deliver(); setScreen('money'); return }
    setStep(null)                                  // turn: whose, from the names of this group
    const index = new NameIndex(group.members.map((m) => personOf(m)))
    const who = index.mentions(step.said)[0]?.member.id
    if (who) { void pickMember(who); return }
    const names = { speak: group.members.map((m) => m.name_devanagari || m.name_roman).join(', '),
      show: group.members.map((m) => m.name_roman).join(', ') }
    setScreen('grid')
    speaker.cancel()
    void speaker.speak(say('vm_turn_unknown', { names }))
  }
  const saidFor = (place: Place) => (said?.place === place ? said : null)
  /** Her sentence is read once: the screen keeps its key, and opened again later it starts fresh. */
  const saidUsed = () => setSaid((s) => (s ? { ...s, text: undefined } : s))

  /** Start (or resume) a meeting. This tap also unlocks sound and asks for the mic, once. */
  function start(startNew: boolean) {
    unlockAudio()
    void run(async () => {
      const mic = caps.recognition && caps.secure ? await requestMic() : 'denied'
      await speaker.init()
      setCaps((c) => ({ ...c, mic, hindiVoice: speaker.voiceName() }))
      const m = await meetingStore.startMeeting({ startNew })
      setMeeting(m)
      setRecheck(new Set())
      if (stageOf(m) === 'quorum') {     // the office bearers open it with their fingerprints first
        setScreen('quorum')
        return
      }
      await refreshMeeting(m.id)
      if (m.resumed && m.present_member_ids?.length) setScreen('grid')
      else toAttendance()
    })
  }

  function toAttendance() {
    const start = phrase(phrases, 'start_meeting')
    const notice = phrase(phrases, 'recording_notice')
    const line = { speak: `${start.speak} ${notice.speak}`, show: `${start.show} ${notice.show}` }
    setBanner(line)
    setClosing({ active: false, saved: [] })
    setScreen('attendance')
    void speaker.speak(line)        // nothing is listening on this screen: taps only
  }

  /** The opening quorum is complete (or two opened it with a reason): take attendance. */
  function opened(m: Meeting) {
    setMeeting(m)
    void run(async () => {
      setMeetings(await meetingStore.meetings())
      await refreshMeeting(m.id)
      toAttendance()
    })
  }

  function toSeal(meetingId: Id) {
    speaker.cancel()
    stopClosing()
    setSealFor(meetingId)
    setScreen('seal')
  }

  function saveAttendance(ids: Id[]) {
    if (!meeting) return
    speaker.cancel()
    void run(async () => {
      await meetingStore.markPresent(meeting.id, group?.members.map((m) => m.id) ?? ids, ids)
      setMeeting({ ...meeting, present_member_ids: ids })
      await refreshMeeting(meeting.id)
      setScreen('grid')
    })
  }

  function createGroup(body: GroupIn) {
    void run(async () => {
      setGroup(await groupAdmin.saveGroup(body))
      setMeetings([])
      setScreen('members')
    })
  }

  async function saveGroup(body: GroupIn) {
    setGroup(await groupAdmin.saveGroup(body))
  }

  async function addMember(body: MemberIn) {
    await groupAdmin.addMember(body)
    setGroup(await meetingStore.group())
  }

  async function removeMember(id: Id) {
    await groupAdmin.removeMember(id)
    setGroup(await meetingStore.group())
  }

  function reset(withDemo: boolean) {
    const question = withDemo
      ? 'Sab mitaakar demo samooh (10 didi) load karein?'
      : 'Sab kuch mita kar bilkul shuru se? Samooh, sadasya aur saari meetings mit jaayengi.'
    if (!window.confirm(question)) return
    void run(async () => {
      await groupAdmin.reset(withDemo)
      setMeeting(null)
      setSummary(null)
      setRecheck(new Set())
      const g = await loadAll()
      setScreen(g ? 'home' : 'setup')
    })
  }

  function loadDemo() {
    void run(async () => {
      await groupAdmin.reset(true)
      await loadAll()
      setScreen('home')
    })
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
    if (meeting) void refreshMeeting(meeting.id).catch((err) => setError(message(err)))
  }, [memberId, meeting, refreshMeeting])

  /** Start her turn. If she was marked absent, she arrived late: mark her present first. */
  async function pickMember(id: Id) {
    if (!meeting) return
    const absent = summary?.members.find((m) => m.member_id === id)?.status === 'absent'
    if (absent) {
      const present = [...new Set([...(meeting.present_member_ids ?? []), id])]
      try {
        await meetingStore.markAttendance(meeting.id, [{ member_id: id, present: true, late: true }])
        setMeeting({ ...meeting, present_member_ids: present })
        await refreshMeeting(meeting.id)
      } catch (err) {
        setError(message(err))
        return
      }
    }
    setMemberId(id)
    setScreen('turn')
  }

  function closeMeeting() {
    if (!meeting) return
    void run(async () => {
      await refreshMeeting(meeting.id)   // fresh totals before the treasurer counts
      setScreen('summary')
    })
  }

  function counted(result: CashCount) {
    if (!meeting) return
    if (result.closed) setMeeting({ ...meeting, status: 'closed' })
    if (!result.matches && !result.explained) setRecheck((prev) => new Set([...prev, ...result.recheck_member_ids]))
    void refreshMeeting(meeting.id).catch((err) => setError(message(err)))
  }

  function goHome() {
    setMeeting(null)
    setRecheck(new Set())
    nav('home')
  }

  const issues = problems(caps)
  const member = group?.members.find((m) => m.id === memberId) ?? null

  if (screen === 'loading') {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center gap-3 bg-ivory text-primary">
        <span aria-hidden className="flex size-16 items-center justify-center rounded-2xl bg-primary text-[1.75rem] font-bold text-surface shadow-[var(--shadow-card)]">
          ले
        </span>
        <LoaderCircle className="size-8 animate-spin" aria-label={tt('Load ho raha hai')} />
      </div>
    )
  }
  if (screen === 'setup' || !group) {
    return <Setup busy={busy} error={error} onCreate={createGroup} onDemo={loadDemo} />
  }
  if (screen === 'notes' && notesFor) {
    return (
      <NotesScreen key={`${notesFor.id}-${notesFor.fresh}`} meetingId={notesFor.id} groupName={group.name} phrases={phrases}
        listener={listener} speaker={speaker} fresh={notesFor.fresh} onBack={() => { setNotesFor(null); goHome() }} />
    )
  }
  if (screen === 'members') {
    return <Members group={group} speaker={speaker} listener={listener} onAdd={addMember} onRemove={removeMember} onNav={nav}
      onOfficeBearers={() => setScreen('officeBearers')} />
  }
  if (screen === 'officeBearers') {
    return <OfficeBearers group={group} speaker={speaker} onNav={nav}
      onBack={() => setScreen(meeting?.status === 'opening' ? 'quorum' : 'members')} />
  }
  if (screen === 'quorum' && meeting) {
    return <Quorum key={meeting.id} group={group} meeting={meeting} speaker={speaker} listener={listener} onOpened={opened}
      onBack={goHome} onRestart={() => start(true)} onOfficeBearers={() => setScreen('officeBearers')} />
  }
  if (screen === 'seal' && sealFor) {
    return <Seal key={sealFor} group={group} meetingId={sealFor} speaker={speaker} onHome={goHome}
      onLedger={() => nav('ledger')} />
  }
  if (screen === 'ledger') {
    return <Ledger group={group} summary={summary} onNav={nav} speaker={speaker}
      meetingOpen={meeting?.status === 'open' || meetings.some((m) => m.status === 'open')} />
  }
  if (screen === 'settings') {
    return <Settings group={group} caps={caps} busy={busy} onSaveGroup={saveGroup} onReset={reset} onNav={nav}
      speaker={speaker} voiceSample={phrase(phrases, 'ask_amount', [group.members[0]?.name_devanagari ?? 'सुनीता', group.members[0]?.name_roman ?? 'Sunita'])}
      onVoiceChanged={(name) => setCaps((c) => ({ ...c, hindiVoice: name }))}
      onProfile={() => setScreen('profile')} onCutoff={() => setScreen('cutoff')}
      onQrTransfer={() => setScreen('qrTransfer')} />
  }
  if (screen === 'attendance' && meeting) {
    return (
      <Attendance key={saidFor('attendance')?.n ?? 0} said={saidFor('attendance')?.text} onSaid={saidUsed}
        groupName={group.name} members={group.members} initial={meeting.present_member_ids ?? []} line={banner}
        busy={busy} onDone={saveAttendance} onBack={() => { speaker.cancel(); nav('home') }}
        speaker={speaker} listener={listener} />
    )
  }
  if (screen === 'agenda' && meeting) {
    return <Agenda groupName={group.name} meetingId={meeting.id} speaker={speaker} onBack={() => setScreen('grid')} />
  }
  if (screen === 'requests' && meeting) {
    return <Requests key={saidFor('meeting_loan')?.n ?? 0} said={saidFor('meeting_loan')?.text} onSaid={saidUsed}
      groupName={group.name} meetingId={meeting.id} members={group.members} speaker={speaker} listener={listener}
      onBack={() => setScreen('grid')} onProposed={() => setProposalsKey((k) => k + 1)} />
  }
  if (screen === 'money' && meeting) {
    return <GroupMoney key={saidFor('group_money')?.n ?? 0} said={saidFor('group_money')?.text} onSaid={saidUsed}
      groupName={group.name} meetingId={meeting.id} speaker={speaker} listener={listener} onBack={() => setScreen('grid')}
      onDone={() => { setProposalsKey((k) => k + 1); void refreshMeeting(meeting.id) }} />
  }
  if (screen === 'attention') {
    return <Attention groupName={group.name} speaker={speaker} onBack={() => setScreen(meeting ? 'grid' : 'home')} />
  }
  if (screen === 'grid' && meeting) {
    return (
      <MemberGrid group={group} summary={summary} recheck={recheck} problems={issues}
        demoHelper={demoHelper} onToggleDemoHelper={() => setDemoHelper((d) => !d)}
        onPick={(id) => void pickMember(id)}
        onAttendance={() => { setBanner(phrase(phrases, 'start_meeting')); setScreen('attendance') }}
        onClose={closeMeeting} onNav={nav}
        recording={{ ...rec, speaker: group.members.find((m) => m.id === speakerTag)?.name_roman ?? null }}
        canRecord={Boolean(listener)} onToggleRecording={toggleRecording} onTagSpeaker={setSpeakerTag}
        onNotes={() => { recorder.stop(); flushRef.current(); openNotes(meeting.id, true) }}
        onMore={(to) => { speaker.cancel(); setScreen(to) }} attention={attention}
        proposals={<ProposalsPanel meetingId={meeting.id} speaker={speaker} listener={listener} refreshKey={proposalsKey}
          skip={['meeting_open', 'meeting_seal']} onDecided={() => void refreshMeeting(meeting.id).then(() => loadAll())} />} />
    )
  }
  if (screen === 'turn' && meeting && member) {
    return (
      <Turn key={member.id} groupName={group.name} meetingId={meeting.id} member={member} phrases={phrases}
        listener={listener} speaker={speaker} usualSavings={group.savings_per_meeting} demoHelper={demoHelper} onFinish={finishTurn}
        today={summary?.members.find((m) => m.member_id === member.id)} />
    )
  }
  if (screen === 'summary' && summary) {
    return (
      <SummaryScreen summary={summary} group={group} listener={listener} speaker={speaker} demoHelper={demoHelper}
        onCounted={counted} onBack={() => setScreen('grid')} onLedger={() => setScreen('ledger')} onHome={goHome}
        onSeal={() => toSeal(summary.meeting.id)}
        closing={{ ...closing, interim: closing.active ? rec.interim : '' }} onClosingQuestion={closingQuestion}
        onStopClosing={stopClosing} onTypeClosing={typeClosing} onNotes={() => meeting && openNotes(meeting.id, true)} />
    )
  }
  if (screen === 'profile') {
    return <GroupProfile group={group} speaker={speaker} listener={listener} onNav={nav} />
  }
  if (screen === 'cutoff') {
    return <Cutoff group={group} speaker={speaker} onNav={nav} onDone={() => setScreen('settings')} />
  }
  if (screen === 'qrTransfer') {
    return <QrTransfer group={group} onNav={nav} onDone={() => setScreen('settings')} />
  }
  if (screen === 'practice') {
    return <Practice group={group} speaker={speaker} listener={listener} onNav={nav} onDone={goHome} />
  }
  if (screen === 'messages') {
    return <MessagesLog group={group} onNav={nav} />
  }
  return <Home group={group} meetings={meetings} problems={issues} busy={busy} error={error} onStart={start} onNav={nav}
    onNotes={(id) => openNotes(id, false)} onSeal={toSeal} onPractice={() => setScreen('practice')}
    onMessages={() => setScreen('messages')} />
}
