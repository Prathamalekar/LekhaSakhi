// Her voice home ("Sakhi se boliye"): she says what she wants, the app opens it. Online the server's
// Gemini picks the screen; offline the phone's own rules and, once downloaded, its own small model.
// Each answer says who decided, so a tester can see it. Typing works too, for a phone with no mic.
import { Download, LoaderCircle, Mic, Send } from 'lucide-react'
import { useEffect, useState, type Ref } from 'react'
import { Button } from '../../components/ui'
import type { Place } from '../../flow/route'
import * as model from '../../store/intentModel'
import { decide, type Decision } from '../../store/route'
import { downloadListeningPack, listeningPack, type ListeningPack } from '../../store/speech'
import { say } from '../../voice/readback'
import type { Listener, Speaker } from '../../voice/types'

const BY: Record<NonNullable<Decision['by']>, string> = {
  gemini: 'Gemini ne samjha (internet)',
  model: 'Phone ke model ne samjha (bina internet)',
  rules: 'Shabdon se samjha',
}

type ModelState =
  | { kind: 'checking' | 'absent' | 'loading' }
  | { kind: 'downloading'; fraction: number }
  | { kind: 'ready'; warmMs: number }
  | { kind: 'failed'; message: string }

const megabytes = (bytes: number) => Math.round(bytes / 1_000_000)

// Why the phone could not listen, in words she (or the tester) can act on.
const MIC_PROBLEM: Record<string, string> = {
  'language-unavailable': 'Phone mein Hindi sunne ka offline pack nahi hai, aur internet bhi nahi. Internet chalu kijiye, ya neeche likhiye.',
  network: 'Internet nahi hai, aur phone mein Hindi ka offline pack nahi hai. Neeche likh kar bataiye.',
  'not-allowed': 'Mic ki anumati nahi hai: phone ki Settings mein Lekha Sakhi ko mic dijiye.',
  'not-supported': 'Is phone mein sunne ki seva nahi hai. Neeche likh kar bataiye.',
  busy: 'Mic abhi kisi aur kaam mein hai. Thodi der baad dabaiye.',
}

export function SpeakToGo({ speaker, listener, places, onPlace, micRef }: {
  speaker: Speaker
  listener: Listener | null
  places: Place[]
  onPlace: (decision: Decision) => void
  micRef?: Ref<HTMLButtonElement>      // the screen's own Boliye button presses this one
}) {
  const [busy, setBusy] = useState<'listening' | 'thinking' | null>(null)
  const [heard, setHeard] = useState('')
  const [typed, setTyped] = useState('')
  const [result, setResult] = useState<string | null>(null)
  const [micProblem, setMicProblem] = useState<string | null>(null)
  const [pack, setPack] = useState<ListeningPack | 'asking'>('unknown')
  const [state, setState] = useState<ModelState>({ kind: 'checking' })

  async function load() {
    setState({ kind: 'loading' })
    try {
      const m = await model.loadModel()
      setState({ kind: 'ready', warmMs: m.warmMs })
    } catch (err) {
      setState({ kind: 'failed', message: err instanceof Error ? err.message : String(err) })
    }
  }

  // A model kept on this phone is loaded at once, so it is ready when the internet is not.
  useEffect(() => {
    let alive = true
    void listeningPack().then((p) => { if (alive) setPack(p) })
    void model.modelKept().then((kept) => {
      if (!alive) return
      if (kept) void load()
      else setState({ kind: 'absent' })
    })
    return () => { alive = false }
  }, [])

  async function download() {
    setState({ kind: 'downloading', fraction: 0 })
    try {
      await model.downloadModel((fraction) => setState({ kind: 'downloading', fraction }))
      await load()
    } catch (err) {
      setState({ kind: 'failed', message: err instanceof Error ? err.message : String(err) })
    }
  }

  async function getPack() {
    setPack('asking')
    setPack(await downloadListeningPack())
  }

  async function go(text: string) {
    setHeard(text)
    setBusy('thinking')
    const decision = await decide(text, places)
    setBusy(null)
    speaker.cancel()
    if (!decision.place) {
      setResult(null)
      void speaker.speak(say('route_not_understood'))
      return
    }
    setResult(decision.by ? BY[decision.by] : null)
    void speaker.speak(say(`route_to_${decision.place}`))
    onPlace(decision)
  }

  async function listen() {
    if (!listener) return
    speaker.cancel()
    setResult(null)
    setMicProblem(null)
    setBusy('listening')
    const got = await listener.listen({ timeoutMs: 8000, onInterim: setHeard })
    setBusy(null)
    if (got.kind === 'heard' && got.alternatives[0]?.text) await go(got.alternatives[0].text)
    else if (got.kind === 'error') setMicProblem(MIC_PROBLEM[got.error] ?? `Mic nahi chala (${got.error}). Neeche likh kar bataiye.`)
    else void speaker.speak(say('route_not_understood'))
  }

  return (
    <section className="space-y-3 rounded-2xl bg-emerald-900 p-4 text-white shadow-sm">
      <div className="flex items-center gap-4">
        <button type="button" ref={micRef} disabled={!listener || busy !== null} onClick={() => void listen()} aria-label="Sakhi se boliye"
          className="flex size-20 shrink-0 items-center justify-center rounded-full bg-white text-emerald-800 shadow-lg disabled:opacity-60">
          {busy === 'thinking' ? <LoaderCircle className="size-10 animate-spin" aria-hidden /> : <Mic className={`size-10 ${busy === 'listening' ? 'text-rose-600' : ''}`} aria-hidden />}
        </button>
        <div className="space-y-1">
          <p className="text-xl font-bold">{busy === 'listening' ? 'Sun rahi hoon… boliye' : 'Sakhi se boliye'}</p>
          <p className="text-emerald-100">Jaise: "meri bachat batao" ya "mujhe paanch hazaar ka loan chahiye"</p>
        </div>
      </div>
      {heard && <p lang="hi" className="rounded-xl bg-emerald-800 px-3 py-2 text-lg">"{heard}"</p>}
      {result && <p className="text-sm text-emerald-200">{result}</p>}
      {micProblem && <p className="rounded-xl bg-amber-100 px-3 py-2 text-base text-amber-950">{micProblem}</p>}
      <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (typed.trim()) void go(typed) }}>
        <input value={typed} onChange={(e) => setTyped(e.target.value)} placeholder="Ya yahan likhiye"
          className="min-h-12 min-w-0 flex-1 rounded-xl bg-white px-3 text-lg text-stone-900 placeholder:text-stone-400" />
        <button type="submit" aria-label="Jaiye" disabled={busy !== null} className="flex min-h-12 min-w-12 items-center justify-center rounded-xl bg-white text-emerald-800">
          <Send className="size-6" aria-hidden />
        </button>
      </form>
      <div className="text-sm text-emerald-100">
        {state.kind === 'absent' && (
          <Button kind="secondary" icon={Download} onClick={() => void download()}>
            Bina internet samajhne ka model ({megabytes(model.MODEL_BYTES)} MB, ek baar)
          </Button>
        )}
        {state.kind === 'downloading' && <p>Model aa raha hai… {Math.round(state.fraction * 100)}%</p>}
        {state.kind === 'loading' && <p>Phone ka model khul raha hai…</p>}
        {state.kind === 'ready' && <p>Phone ka model taiyaar hai: bina internet bhi samjhegi ({state.warmMs} ms).</p>}
        {state.kind === 'failed' && <p className="text-amber-200">{state.message}</p>}
      </div>
      <div className="text-sm text-emerald-100">
        {pack === 'available' && (
          <Button kind="secondary" icon={Download} onClick={() => void getPack()}>Bina internet sunne ke liye Hindi pack</Button>
        )}
        {(pack === 'pending' || pack === 'asking') && <p>Hindi sunne ka pack phone utaar raha hai (Wi-Fi par, kuch der mein). Tab tak internet se sunegi.</p>}
        {pack === 'installed' && <p>Hindi sunne ka pack phone mein hai: bina internet bhi sunegi.</p>}
      </div>
    </section>
  )
}
