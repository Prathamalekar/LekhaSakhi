// The app's start: learn who this phone is, pick the mode (app/mode.ts), and show its screens.
// In a browser there is no device key; on localhost the server's DEV_SIGN_IN answers for the
// development user, and the console runs, meeting included.
import { LoaderCircle } from 'lucide-react'
import { useEffect, useState } from 'react'
import { NavTargets } from '../components/navTargets'
import { MeHome } from '../screens/me/Home'
import { NotReady } from '../screens/shared/NotReady'
import * as session from '../store/session'
import type { Me, Phrases } from '../store/types'
import { GroupApp } from './GroupApp'
import { isNative, modeFor, navFor, type Mode } from './mode'

interface Started {
  mode: Mode
  me: Me | null
  phrases: Phrases
}

async function start(): Promise<Started> {
  const native = isNative()
  const bound = native ? await session.bound() : false
  let me: Me | null = null
  if (!native || bound) {
    try {
      if (native) await session.signIn()
      me = await session.me()
    } catch {
      me = null                       // the browser still runs (its calls say what is wrong)
    }
  }
  const phrases = await session.loadConfig().then((c) => c.phrases, () => ({}))
  return { mode: modeFor({ native, bound, me }), me, phrases }
}

export default function App() {
  const [started, setStarted] = useState<Started | null>(null)

  useEffect(() => {
    let alive = true
    void start().then((s) => { if (alive) setStarted(s) })
    return () => { alive = false }
  }, [])

  if (!started) {
    return (
      <div className="flex min-h-screen items-center justify-center text-emerald-700">
        <LoaderCircle className="size-10 animate-spin" aria-label="Loading" />
      </div>
    )
  }
  const { mode, me, phrases } = started
  if (mode === 'meeting' || mode === 'console') {
    return (
      <NavTargets.Provider value={navFor(mode)}>
        <GroupApp mode={mode} phrases={phrases} />
      </NavTargets.Provider>
    )
  }
  if (mode === 'me' && me) return <MeHome me={me} />
  return <NotReady mode={mode} />
}
