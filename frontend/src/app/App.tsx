// The app's start: learn who this phone is, pick the mode (app/mode.ts), and show its screens.
// In a browser there is no device key; on localhost the server's DEV_SIGN_IN answers for the
// development user, and the console runs, meeting included. Inside the Android app the phone's
// own key signs in, and a phone that runs meetings (the group phone, or her own when she may run
// them) opens its encrypted event log (store/device), so a meeting runs offline and syncs later.
import { ArrowLeft, LoaderCircle } from 'lucide-react'
import { useEffect, useState } from 'react'
import { NavTargets } from '../components/navTargets'
import { MeApp } from './MeApp'
import { Enrol } from '../screens/shared/Enrol'
import { SignIn } from '../screens/shared/SignIn'
import * as device from '../store/device'
import * as session from '../store/session'
import { ApiError, shown, type Me, type Phrases } from '../store/types'
import { GroupApp } from './GroupApp'
import { isNative, keepsMeetingLog, managesGroup, modeFor, navFor, type Mode } from './mode'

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

export default function App() {
  const [started, setStarted] = useState<Started | null>(null)
  const [round, setRound] = useState(0)
  const [managing, setManaging] = useState(false)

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
      <div className="flex min-h-screen items-center justify-center text-emerald-700">
        <LoaderCircle className="size-10 animate-spin" aria-label="Loading" />
      </div>
    )
  }
  const { mode, me, phrases, problem } = started
  if (mode === 'meeting' || mode === 'console') {
    return (
      <NavTargets.Provider value={navFor(mode)}>
        <GroupApp mode={mode} phrases={phrases} />
      </NavTargets.Provider>
    )
  }
  if (mode === 'me' && me && managing) {
    // Her own phone, showing the group's screens, signed in as her; the server checks each call. When
    // she may run meetings, the meeting goes through this phone's own event log, offline too.
    return (
      <NavTargets.Provider value={navFor('console')}>
        <button type="button" onClick={() => setManaging(false)}
          className="fixed bottom-24 left-4 z-50 flex min-h-12 items-center gap-2 rounded-full bg-emerald-800 px-4 text-white shadow-lg">
          <ArrowLeft className="size-5" aria-hidden /> Mera khata
        </button>
        <GroupApp mode="console" phrases={phrases} />
      </NavTargets.Provider>
    )
  }
  if (mode === 'me' && me) return <MeApp me={me} onManage={managesGroup(me) ? () => setManaging(true) : undefined} />
  if (mode === 'enrol') return <Enrol onDone={again} />
  return <SignIn reason={problem} onRetry={again} />
}
