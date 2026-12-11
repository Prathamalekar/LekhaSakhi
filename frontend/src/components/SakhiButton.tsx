// Sakhi, one button on every screen (her own phone, the group phone and the console). Online, the
// server's Gemini answers with the app's own tools (store/sakhi): it may open a screen, which opens
// at once so she sees it, or draft a goal, a diary entry or a loan request, which is read back and
// kept only after her "haan". Offline, or with no Gemini on the server, the phone's own rules and
// small model open the screen she asked for. Listen or speak, never both.
import { Bot, Check, LoaderCircle, Mic, MicOff, Send, Sparkles, Volume2, WifiOff, X, Zap } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type { Place } from '../flow/route'
import { MIC_DELAY_MS } from '../flow/states'
import * as sakhi from '../store/sakhi'
import type { Id, Line } from '../store/types'
import { ApiError } from '../store/types'
import { getAssistant, useAssistant } from '../voice/assistantStore'
import { yesNo } from '../voice/parse/intents'
import { say } from '../voice/readback'
import { closeSakhi, openPlace, useSakhiBus } from '../voice/sakhiBus'
import type { Listener, Speaker } from '../voice/types'

type Status = 'idle' | 'listening' | 'thinking' | 'speaking'

interface Pending { kind: sakhi.PendingKind; id: Id; line: Line; decided?: string }

interface Message {
  id: number
  role: 'her' | 'sakhi'
  line: Line
  by?: 'gemini' | 'fallback' | 'offline'
  pending?: Pending
}

const PENDING_TITLE: Record<sakhi.PendingKind, string> = {
  goal: 'Naya lakshya', income: 'Diary mein likhna', loan_request: 'Loan ki arzi', fund_action: 'Samooh ke paise se',
}

export function SakhiButton({ speaker, listener, places, memberId, raised = false }: {
  speaker: Speaker
  listener: Listener | null
  places: Place[]           // what this phone may open for this person
  memberId: Id | null
  raised?: boolean          // her phone's screens have a bottom bar: sit above it
}) {
  const bus = useSakhiBus()
  const env = useAssistant()                      // the group's screens: the meeting and whether the mic is in use
  const [tapped, setTapped] = useState(false)
  const [status, setStatus] = useState<Status>('idle')
  const [interim, setInterim] = useState('')
  const [typed, setTyped] = useState('')
  const [messages, setMessages] = useState<Message[]>([])
  const scroller = useRef<HTMLDivElement>(null)
  const micBusy = env.micBusy
  const canListen = Boolean(listener) && !micBusy
  const busy = status !== 'idle'

  useEffect(() => { scroller.current?.scrollTo({ top: scroller.current.scrollHeight, behavior: 'smooth' }) }, [messages.length, interim])

  const open = tapped || bus.sheet.open

  // A screen's own mic button: open and listen at once.
  useEffect(() => {
    if (bus.sheet.open && bus.sheet.listen) void listen()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [bus.sheet.n])

  function push(m: Omit<Message, 'id'>) {
    setMessages((all) => [...all, { ...m, id: (all.at(-1)?.id ?? 0) + 1 }])
  }

  async function speak(line: Line) {
    setStatus('speaking')
    listener?.abort()                             // never listen while speaking
    speaker.cancel()
    await speaker.speak(line)
  }

  function close() {
    listener?.abort()
    setStatus('idle')
    setTapped(false)
    closeSakhi()
  }

  /** "kholo": the screen opens now, and the sheet closes so she sees it. */
  function go(place: Place, amount: number | null) {
    openPlace(place, amount)
    close()
  }

  async function ask(question: string) {
    const text = question.trim()
    if (!text) return
    push({ role: 'her', line: { speak: text, show: text } })
    setStatus('thinking')
    try {
      const out = await sakhi.ask(text, places, memberId, getAssistant().meetingId)
      if (out.kind === 'offline') {
        const place = out.decision.place
        const line = place ? say(`route_to_${place}`) : say('route_not_understood')
        push({ role: 'sakhi', line, by: 'offline' })
        await speak(line)
        setStatus('idle')
        if (place) go(place, out.decision.amount)
        return
      }
      const r = out.reply
      const pending = r.pending ? { kind: r.pending.kind, id: r.pending.id, line: r.pending.line } : undefined
      push({ role: 'sakhi', line: r.answer, by: r.via === 'gemini' ? 'gemini' : 'fallback', pending })
      await speak(r.answer)
      setStatus('idle')
      if (r.open) go(r.open.place, r.open.amount)
      else if (pending) await listenForYes(pending, 1)
    } catch (err) {
      push({ role: 'sakhi', line: err instanceof ApiError ? { speak: err.speak ?? err.show, show: err.show } : say('route_not_understood') })
      setStatus('idle')
    }
  }

  /** Nothing counts before "haan": the reply goes to the route of the draft's kind. */
  async function answer(p: Pending, said: { text?: string; decision?: 'yes' | 'no' }, attempt: number) {
    setStatus('thinking')
    try {
      const r = await sakhi.answerPending(p.kind, p.id, said)
      if (r.result !== 'unclear') {
        setMessages((all) => all.map((m) => m.pending?.id === p.id ? { ...m, pending: { ...p, decided: r.result } } : m))
        if (p.kind === 'fund_action' && r.result === 'submitted') getAssistant().onMoneyChanged?.()
      }
      push({ role: 'sakhi', line: r.line })
      await speak(r.line)
      setStatus('idle')
      if (r.result === 'unclear' && attempt < 2) await listenForYes(p, attempt + 1)
    } catch (err) {
      push({ role: 'sakhi', line: err instanceof ApiError ? { speak: err.speak ?? err.show, show: err.show } : say('route_not_understood') })
      setStatus('idle')
    }
  }

  async function listenForYes(p: Pending, attempt: number) {
    if (!listener || micBusy) return              // the Haan / Nahi buttons still work
    setStatus('listening')
    await new Promise((r) => setTimeout(r, MIC_DELAY_MS))
    const heard = await listener.listen({ timeoutMs: 6000, onInterim: setInterim })
    setInterim('')
    setStatus('idle')
    if (heard.kind !== 'heard') return
    const top = heard.alternatives[0]?.text ?? ''
    push({ role: 'her', line: { speak: top, show: top } })
    const decision = heard.alternatives.map((a) => yesNo(a.text)).find(Boolean) ?? undefined
    await answer(p, { text: top, decision }, attempt)
  }

  async function listen() {
    if (!listener || micBusy) return
    speaker.cancel()
    setStatus('listening')
    await new Promise((r) => setTimeout(r, MIC_DELAY_MS))
    const heard = await listener.listen({ timeoutMs: 8000, onInterim: setInterim })
    setInterim('')
    setStatus('idle')
    if (heard.kind === 'heard' && heard.alternatives[0]?.text) await ask(heard.alternatives[0].text)
    else if (heard.kind === 'error') push({ role: 'sakhi', line: { speak: '', show: `Mic nahi chala (${heard.error}). Neeche likh kar poochhiye.` } })
  }

  const place = raised ? 'bottom-40' : 'bottom-24 sm:bottom-6'
  if (!open) {
    return (
      <button type="button" onClick={() => setTapped(true)} aria-label="Sakhi se poochhiye"
        className={`fixed ${place} right-4 z-30 flex animate-pop items-center gap-2 rounded-full bg-gradient-to-br from-violet-600 via-fuchsia-600 to-emerald-600 py-3 pl-3 pr-5 text-white shadow-xl shadow-violet-900/30`}>
        <span className="relative flex size-10 items-center justify-center rounded-full bg-white/20">
          <span className="absolute inset-0 animate-ring rounded-full bg-white/30" />
          <Sparkles className="relative size-5" aria-hidden />
        </span>
        <span className="text-left leading-tight"><b className="block">Sakhi</b><span className="text-sm text-white/80">se poochhiye</span></span>
      </button>
    )
  }

  return (
    <div className="fixed inset-0 z-40 flex items-end justify-end bg-stone-900/30 backdrop-blur-[2px] sm:items-stretch" onClick={close}>
      <aside onClick={(e) => e.stopPropagation()} aria-label="Sakhi"
        className="flex h-[85vh] w-full animate-fade-up flex-col overflow-hidden rounded-t-3xl bg-[#fbf7ef] shadow-2xl sm:h-full sm:w-[440px] sm:rounded-none sm:rounded-l-3xl">
        <header className="flex items-center gap-3 bg-gradient-to-r from-violet-700 via-fuchsia-700 to-emerald-700 px-5 py-4 text-white">
          <span className="flex size-11 items-center justify-center rounded-2xl bg-white/20 text-xl font-black">स</span>
          <div className="flex-1 leading-tight">
            <p className="text-lg font-bold">Sakhi</p>
            <p className="text-sm text-white/80">
              {status === 'listening' ? 'Sun rahi hoon…' : status === 'thinking' ? 'Soch rahi hoon…' : status === 'speaking' ? 'Bol rahi hoon…' : 'Poochhiye, ya boliye "… kholo"'}
            </p>
          </div>
          <button type="button" onClick={close} aria-label="Band karein" className="rounded-full p-2 hover:bg-white/15"><X className="size-5" /></button>
        </header>

        <div ref={scroller} className="flex-1 space-y-3 overflow-y-auto px-4 py-4">
          {messages.length === 0 && (
            <div className="space-y-2 rounded-3xl bg-white p-4 shadow-sm ring-1 ring-stone-200">
              <p className="text-lg"><b>Namaste!</b> Main Sakhi hoon. Mic dabakar boliye.</p>
              <p className="text-stone-600">Jaise: "meri bachat kitni hai", "beti ki padhai ke liye paanch saal mein pachaas hazaar", "yojanaayein kholo".</p>
              <p className="text-sm text-stone-500">Paisa hamesha khaate se aata hai, AI se nahi. Kuch bhi aapke "haan" ke bina nahi rakha jaata.</p>
            </div>
          )}
          {messages.map((m) => m.role === 'her' ? (
            <div key={m.id} className="flex justify-end">
              <p lang="hi" className="max-w-[85%] rounded-3xl rounded-br-md bg-emerald-700 px-4 py-2.5 text-lg text-white shadow">{m.line.show}</p>
            </div>
          ) : (
            <div key={m.id} className="max-w-[90%] rounded-3xl rounded-tl-md bg-white px-4 py-3 shadow-sm ring-1 ring-stone-200">
              <p className="text-lg font-semibold text-stone-900">{m.line.show}</p>
              {m.pending && (
                <div className="mt-3 space-y-2 rounded-2xl bg-amber-50 p-3 ring-2 ring-amber-300">
                  <p className="font-bold text-stone-900">{PENDING_TITLE[m.pending.kind]}</p>
                  {m.pending.decided ? (
                    <p className="inline-flex items-center gap-1 rounded-full bg-stone-200 px-2.5 py-0.5 text-sm font-semibold text-stone-800">
                      {['kept', 'submitted'].includes(m.pending.decided) ? <><Check className="size-4" aria-hidden /> Ho gaya</> : 'Nahi rakha'}
                    </p>
                  ) : (
                    <div className="grid grid-cols-2 gap-2">
                      <button type="button" disabled={busy} onClick={() => { listener?.abort(); void answer(m.pending!, { decision: 'yes' }, 1) }}
                        className="min-h-12 rounded-xl bg-emerald-600 text-lg font-bold text-white disabled:opacity-50">Haan ✓</button>
                      <button type="button" disabled={busy} onClick={() => { listener?.abort(); void answer(m.pending!, { decision: 'no' }, 1) }}
                        className="min-h-12 rounded-xl bg-rose-600 text-lg font-bold text-white disabled:opacity-50">Nahi ✗</button>
                    </div>
                  )}
                </div>
              )}
              {m.by && (
                <div className="mt-2 flex items-center gap-1.5 text-xs">
                  {m.by === 'gemini' && <span className="inline-flex items-center gap-1 rounded-full bg-sky-100 px-2 py-0.5 font-semibold text-sky-800"><Bot className="size-3" aria-hidden /> Gemini</span>}
                  {m.by === 'fallback' && <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2 py-0.5 font-semibold text-emerald-800"><Zap className="size-3" aria-hidden /> Khaate se</span>}
                  {m.by === 'offline' && <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-2 py-0.5 font-semibold text-amber-900"><WifiOff className="size-3" aria-hidden /> Phone ne samjha</span>}
                  {m.line.speak && (
                    <button type="button" disabled={busy} onClick={() => void speak(m.line).then(() => setStatus('idle'))}
                      className="ml-auto rounded-full p-1 text-stone-500" aria-label="Phir se sunaiye"><Volume2 className="size-4" /></button>
                  )}
                </div>
              )}
            </div>
          ))}
          {interim && <p lang="hi" className="text-right text-lg italic text-stone-500">“{interim}”</p>}
          {status === 'thinking' && <p className="flex items-center gap-2 text-stone-500"><LoaderCircle className="size-4 animate-spin" /> Soch rahi hoon…</p>}
        </div>

        <footer className="space-y-2 border-t border-stone-200 bg-white px-4 py-4">
          {micBusy && <p className="text-sm text-amber-800">Mic abhi baari ya recording mein laga hai. Likh kar poochhiye.</p>}
          <div className="flex items-center gap-3">
            <button type="button" onClick={() => void listen()} disabled={!canListen || busy} aria-label="Bolkar poochhiye"
              className={`relative flex size-16 shrink-0 items-center justify-center rounded-full text-white shadow-lg disabled:opacity-60
                ${status === 'listening' ? 'bg-rose-600' : 'bg-gradient-to-br from-violet-600 to-emerald-600'}`}>
              {status === 'listening' && <span className="absolute inset-0 animate-ring rounded-full bg-rose-400" />}
              {canListen ? <Mic className="relative size-7" aria-hidden /> : <MicOff className="relative size-7" aria-hidden />}
            </button>
            <form className="flex flex-1 gap-2" onSubmit={(e) => { e.preventDefault(); if (typed.trim() && !busy) { void ask(typed); setTyped('') } }}>
              <input lang="hi" value={typed} onChange={(e) => setTyped(e.target.value)} placeholder="Ya likh kar poochhiye…"
                className="min-w-0 flex-1 rounded-2xl border border-stone-300 px-3 py-3 text-lg outline-none focus:border-violet-500" />
              <button type="submit" disabled={!typed.trim() || busy} aria-label="Bhejiye"
                className="rounded-2xl bg-violet-700 px-4 text-white disabled:opacity-50"><Send className="size-5" /></button>
            </form>
          </div>
        </footer>
      </aside>
    </div>
  )
}
