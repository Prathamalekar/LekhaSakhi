// The app's start: learn who this phone is, pick the mode (app/mode.ts), and show its screens.
// In a browser there is no device key; on localhost the server's DEV_SIGN_IN answers for the
// development user, and the console runs, meeting included. Inside the Android app the phone's
// own key signs in, and a phone that runs meetings (the group phone, or her own when she may run
// them) opens its encrypted event log (store/device), so a meeting runs offline and syncs later.
import { ArrowLeft, LoaderCircle } from 'lucide-react'
import { useEffect, useState } from 'react'
import { NavTargets } from '../components/navTargets'
import { SakhiButton } from '../components/SakhiButton'
import type { Place } from '../flow/route'
import { applyTextSize } from '../voice/preferences'
import { useAssistant } from '../voice/assistantStore'
import { useSakhiBus } from '../voice/sakhiBus'
import { MeApp } from './MeApp'
import { GROUP_PLACES, ME_PLACES, mePlaces } from './places'
import { listener, speaker } from './voices'
import { Enrol } from '../screens/shared/Enrol'
import { SignIn } from '../screens/shared/SignIn'
import * as device from '../store/device'
import * as session from '../store/session'
import { ApiError, shown, type Me, type Phrases } from '../store/types'
import { GroupApp } from './GroupApp'
import { isNative, keepsMeetingLog, managesGroup, modeFor, navFor, type Mode } from './mode'
import { t as tt, useLanguage } from '../i18n'

interface Started {
  mode: Mode
  me: Me | null
  phrases: Phrases
  problem: string | null
}

const offline = (err: unknown) => err instanceof ApiError && err.status === 0

async function start(): Promise<Started> {
  const native = isNative()
  if (native) device.useThisPhone()
  const bound = native ? await session.bound() : false
  let me: Me | null = null
  let problem: string | null = null
  if (!native || bound) {
    try {
      if (native) await session.signIn()
    } catch (err) {
      if (!offline(err)) problem = shown(err)   // offline, the kept "me" still says who this phone is
    }
    // A phone starts from who signed in last, at once and offline too; the server is asked again
    // in the background. A browser, or a phone that kept nothing, asks first.
    const kept = native && !problem ? await session.keptMe() : null
    if (kept) {
      me = kept
      void session.me().catch(() => undefined)
    } else {
      try {
        me = await session.me()
      } catch (err) {
        me = null                       // the browser still runs (its calls say what is wrong)
        problem ??= native ? shown(err) : null
      }
    }
  }
  if (keepsMeetingLog(native, me) && me) await device.startGroupPhone(me)
  const phrases = (native ? await device.keptPhrases() : null)
    ?? await session.loadConfig().then((c) => c.phrases, () => ({}))
  return { mode: modeFor({ native, bound, me }), me, phrases, problem }
}

/** The one Sakhi button, on every screen. On the group's screens it uses their speaker and mic. */
function Sakhi({ places, memberId, raised }: { places: Place[]; memberId: string | null; raised: boolean }) {
  const env = useAssistant()
  return <SakhiButton speaker={env.speaker ?? speaker} listener={env.listener ?? listener} places={places}
    memberId={memberId} raised={raised} />
}

export default function App() {
  useLanguage()        // a new language renders every screen again, keeping where she is
  const [started, setStarted] = useState<Started | null>(null)
  const [round, setRound] = useState(0)
  const [managing, setManaging] = useState(false)
  const bus = useSakhiBus()

  useEffect(() => { applyTextSize() }, [])

  // "Members kholo" on her own phone opens the group's screens, and "mera khata" brings her back:
  // decided while rendering, once for each place Sakhi asks for.
  const [switchedFor, setSwitchedFor] = useState(0)
  const opening = bus.opening
  if (opening && opening.n !== switchedFor && started?.mode === 'me') {
    setSwitchedFor(opening.n)
    if (!managing && GROUP_PLACES.includes(opening.place) && started.me && managesGroup(started.me)) setManaging(true)
    else if (managing && opening.place !== 'settings' && ME_PLACES.includes(opening.place)) setManaging(false)   // settings: the group's own
  }

  useEffect(() => {
    let alive = true
    void start().then((s) => { if (alive) setStarted(s) })
    return () => { alive = false }
  }, [round])

  const again = () => {
    setStarted(null)
    setRound((n) => n + 1)
  }

  if (!started) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center gap-3 bg-ivory text-primary">
        <span aria-hidden className="flex size-16 items-center justify-center rounded-2xl bg-primary text-[1.75rem] font-bold text-surface shadow-[var(--shadow-card)]">
          ले
        </span>
        <LoaderCircle className="size-8 animate-spin" aria-label={tt('Load ho raha hai')} />
      </div>
    )
  }
  const { mode, me, phrases, problem } = started
  if (mode === 'meeting' || mode === 'console') {
    return (
      <NavTargets.Provider value={navFor(mode)}>
        <GroupApp mode={mode} phrases={phrases} />
        <Sakhi places={[...GROUP_PLACES].filter((p) => mode === 'console' || !['members', 'ledger'].includes(p))} memberId={null} raised={false} />
      </NavTargets.Provider>
    )
  }
  if (mode === 'me' && me && managing) {
    // Her own phone, showing the group's screens, signed in as her; the server checks each call. When
    // she may run meetings, the meeting goes through this phone's own event log, offline too.
    return (
      <NavTargets.Provider value={navFor('console')}>
        <button type="button" onClick={() => setManaging(false)}
          className="fixed bottom-24 left-4 z-40 flex min-h-12 items-center gap-2 rounded-full bg-primary-deep px-4 text-[0.9375rem] font-semibold text-surface shadow-lg hover:bg-primary md:left-72">
          <ArrowLeft className="size-5" aria-hidden /> {tt('Mera khata')}
        </button>
        <GroupApp mode="console" phrases={phrases} />
        <Sakhi places={mePlaces(me, true)} memberId={me.member_id ?? null} raised={false} />
      </NavTargets.Provider>
    )
  }
  if (mode === 'me' && me) {
    return (
      <>
        <MeApp me={me} onManage={managesGroup(me) ? () => setManaging(true) : undefined} />
        <Sakhi places={mePlaces(me, managesGroup(me))} memberId={me.member_id ?? null} raised />
      </>
    )
  }
  if (mode === 'enrol') return <Enrol onDone={again} />
  return <SignIn reason={problem} onRetry={again} />
}
