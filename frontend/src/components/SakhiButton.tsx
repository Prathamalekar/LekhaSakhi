// Sakhi assistant sheet, driven by the ONE fixed centre mic in BottomBar (section 2 & section 6).
// Keeps all existing logic unchanged: Gemini online, phone's own model/rules offline, drafts kept
// only after her "haan". Listen or speak, never both. Never renders a second floating mic button.
import {
  Bot,
  Check,
  CircleStop,
  Hourglass,
  LoaderCircle,
  Mic,
  MicOff,
  Send,
  Volume2,
  WifiOff,
  X,
  Zap,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { setSakhiUi } from '../design/sakhiUi'
import type { Place } from '../flow/route'
import { MIC_DELAY_MS } from '../flow/states'
import { meetingCommand } from '../flow/voiceMeeting'
import * as sakhi from '../store/sakhi'
import type { Id, Line } from '../store/types'
import { ApiError } from '../store/types'
import { getAssistant, useAssistant } from '../voice/assistantStore'
import { yesNo } from '../voice/parse/intents'
import { say } from '../voice/readback'
import { closeSakhi, openPlace, useSakhiBus } from '../voice/sakhiBus'
import type { Listener, Speaker } from '../voice/types'
import { Waveform } from './Waveform'
import { t as tt } from '../i18n'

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
  goal: 'Naya lakshya',
  income: 'Diary mein likhna',
  loan_request: 'Loan ki arzi',
  fund_action: 'Samooh ke paise se',
}

export function SakhiButton({ speaker, listener, places, memberId }: {
  speaker: Speaker
  listener: Listener | null
  places: Place[]
  memberId: Id | null
  raised?: boolean
}) {
  const bus = useSakhiBus()
  const env = useAssistant()
  const [tapped, setTapped] = useState(false)
  const [status, setStatus] = useState<Status>('idle')
  const [interim, setInterim] = useState('')
  const [typed, setTyped] = useState('')
  const [messages, setMessages] = useState<Message[]>([])
  const [micIssue, setMicIssue] = useState<string | null>(null)
  const scroller = useRef<HTMLDivElement>(null)
  const listeningRef = useRef(false)
  const micBusy = env.micBusy
  const canListen = Boolean(listener) && !micBusy
  const busy = status !== 'idle'

  useEffect(() => {
    scroller.current?.scrollTo({ top: scroller.current.scrollHeight, behavior: 'smooth' })
  }, [messages.length, interim, status])

  const open = tapped || bus.sheet.open

  // Mirror status and stop action into the single centre mic in BottomBar.
  useEffect(() => {
    setSakhiUi({
      status,
      open,
      stop: () => {
        listener?.abort()
        setInterim('')
        setStatus('idle')
      },
    })
  }, [status, open, listener])

  // Opening via the centre mic or a screen's mic: open and listen once (StrictMode-safe).
  useEffect(() => {
    if (!bus.sheet.open || !bus.sheet.listen) return
    const timer = setTimeout(() => { void listen() }, 0)
    return () => {
      clearTimeout(timer)
      if (listeningRef.current) {
        listeningRef.current = false
        listener?.abort()
        setInterim('')
        setStatus('idle')
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [bus.sheet.n])

  function push(m: Omit<Message, 'id'>) {
    setMessages((all) => [...all, { ...m, id: (all.at(-1)?.id ?? 0) + 1 }])
  }

  async function speak(line: Line) {
    setStatus('speaking')
    listener?.abort() // never listen while speaking
    speaker.cancel()
    await speaker.speak(line)
  }

  function stopListening() {
    listeningRef.current = false
    listener?.abort()
    setInterim('')
    setStatus('idle')
  }

  function close() {
    listeningRef.current = false
    listener?.abort()
    setStatus('idle')
    setTapped(false)
    closeSakhi()
  }

  /** "kholo": the screen opens now, and the sheet closes so she sees it. A meeting step gets her
   *  sentence too, reads it itself and asks her "haan". */
  function go(place: Place, amount: number | null, said: string | null = null) {
    openPlace(place, amount, said)
    close()
  }

  /** A meeting step said in words ("Geeta aur Rekha nahi aayi"): no model is asked, so nothing can
   *  claim it was done. The step opens with her sentence; its screen reads it back for "haan". */
  function meetingStep(text: string): boolean {
    const place = meetingCommand(text)
    if (!place || !places.includes(place)) return false
    push({ role: 'sakhi', line: say(`route_to_${place}`), by: 'offline' })
    go(place, null, text)
    return true
  }

  async function ask(question: string) {
    const text = question.trim()
    if (!text) return
    setMicIssue(null)
    push({ role: 'her', line: { speak: text, show: text } })
    if (meetingStep(text)) return
    setStatus('thinking')
    try {
      const out = await sakhi.ask(text, places, memberId, getAssistant().meetingId)
      if (out.kind === 'offline') {
        if (out.why === 'no_internet') setSakhiUi({ offline: true })
        const place = out.decision.place
        const line = place ? say(`route_to_${place}`) : say('route_not_understood')
        push({ role: 'sakhi', line, by: 'offline' })
        await speak(line)
        setStatus('idle')
        if (place) go(place, out.decision.amount, text)
        return
      }
      setSakhiUi({ offline: false })
      const r = out.reply
      const pending = r.pending ? { kind: r.pending.kind, id: r.pending.id, line: r.pending.line } : undefined
      push({ role: 'sakhi', line: r.answer, by: r.via === 'gemini' ? 'gemini' : 'fallback', pending })
      await speak(r.answer)
      setStatus('idle')
      if (r.open) go(r.open.place, r.open.amount, text)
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
    if (!listener || micBusy) return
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
    if (!listener || micBusy || listeningRef.current) return
    listeningRef.current = true
    setMicIssue(null)
    speaker.cancel()
    setStatus('listening')
    await new Promise((r) => setTimeout(r, MIC_DELAY_MS))
    if (!listeningRef.current) return
    const heard = await listener.listen({ timeoutMs: 8000, onInterim: setInterim })
    const stillActive = listeningRef.current
    listeningRef.current = false
    setInterim('')
    setStatus('idle')
    if (!stillActive) return
    if (heard.kind === 'heard' && heard.alternatives[0]?.text) {
      await ask(heard.alternatives[0].text)
    } else if (heard.kind === 'error') {
      const msg =
        heard.error === 'not-allowed' || heard.error === 'service-not-allowed'
          ? 'Mic ki ijaazat nahi mili. Chrome/Edge mein http://localhost:5173 kholkar mic allow karein, ya neeche likh kar poochhiye.'
          : heard.error === 'not-supported'
            ? 'Is browser mein bolkar sunne ki suvidha nahi hai. Chrome ya Edge mein kholiye, ya neeche likh kar poochhiye.'
            : heard.error === 'network'
              ? 'Browser ki speech service se sampark nahi hua. Chrome mein http://localhost:5173 kholiye, ya neeche likh kar poochhiye.'
              : `Mic nahi chala (${heard.error}). Neeche likh kar poochhiye.`
      setMicIssue(msg)
      push({ role: 'sakhi', line: { speak: '', show: msg } })
    }
  }

  // The centre mic in BottomBar IS the Sakhi trigger when closed — never show a second floating mic.
  if (!open) return null

  const statusText =
    status === 'listening'
      ? 'Sun rahi hoon…'
      : status === 'thinking'
        ? 'Samajh rahi hoon…'
        : status === 'speaking'
          ? 'Bol rahi hoon…'
          : 'Boliye ya poochhiye'

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={tt('Sakhi se boliye')}
      className="fixed inset-0 z-40 flex items-end justify-end bg-ink/45 sm:items-stretch"
      onClick={close}
    >
      <aside
        onClick={(e) => e.stopPropagation()}
        className="flex h-[88vh] w-full flex-col overflow-hidden rounded-t-[1.5rem] bg-ivory shadow-2xl sm:h-full sm:w-[440px] sm:rounded-none sm:rounded-l-[1.5rem]"
      >
        <header className="flex items-center gap-3 bg-primary px-5 py-4 text-surface">
          <span aria-hidden className="flex size-11 shrink-0 items-center justify-center rounded-2xl bg-primary-deep text-[1.25rem] font-bold">
            स
          </span>
          <div className="min-w-0 flex-1 leading-tight">
            <p className="text-[1.125rem] font-semibold">{tt('Sakhi')}</p>
            <p className="truncate text-[0.875rem] text-sage">{tt(statusText)}</p>
          </div>
          <button
            type="button"
            onClick={close}
            aria-label={tt('Band karein')}
            className="flex min-h-11 items-center gap-1 rounded-2xl bg-primary-deep/60 px-3 text-[0.9375rem] font-semibold text-surface hover:bg-primary-deep"
          >
            <X className="size-4" aria-hidden />
            <span>{tt('Band')}</span>
          </button>
        </header>

        <div ref={scroller} className="flex-1 space-y-3.5 overflow-y-auto px-5 py-4">
          {/* Dedicated Voice – Listening visual state (matching reference) */}
          {status === 'listening' && (
            <div className="animate-pop flex flex-col items-center gap-4 rounded-[1.25rem] border border-turmeric/60 bg-surface p-6 text-center shadow-[var(--shadow-card)]">
              <div className="relative flex size-28 items-center justify-center">
                <span aria-hidden className="absolute inset-0 rounded-full bg-turmeric/35 animate-ring" />
                <span className="relative flex size-20 items-center justify-center rounded-full bg-primary text-surface shadow-[var(--shadow-mic)]">
                  <Mic className="size-9" aria-hidden />
                </span>
              </div>
              <Waveform active size="lg" tone="primary" />
              <div className="space-y-1">
                <p className="text-[1.25rem] font-semibold text-ink">{tt('Sun rahi hoon…')}</p>
                <p className="text-[0.9375rem] text-ink-soft">
                  {interim ? <span lang="hi" className="font-semibold text-ink">“{interim}”</span> : tt('Apni baat aaram se boliye')}
                </p>
              </div>
              <button
                type="button"
                onClick={stopListening}
                className="flex min-h-12 items-center gap-2 rounded-2xl bg-out px-5 py-2.5 text-[1rem] font-semibold text-surface shadow-[var(--shadow-card)] hover:brightness-95"
              >
                <CircleStop className="size-5" aria-hidden />
                <span>{tt('Rokiye')}</span>
              </button>
            </div>
          )}

          {messages.length === 0 && status !== 'listening' && (
            <div className="space-y-3 rounded-[1.125rem] border border-line bg-surface p-5 shadow-[var(--shadow-card)]">
              <p className="text-[1.125rem] font-semibold text-ink">{tt('Namaste! Main Sakhi hoon.')}</p>
              <p className="text-[1rem] text-ink-soft">
                {tt('Neeche mic dabakar boliye, jaise: “meri bachat kitni hai”, “mera loan dikhao”, ya “aaj 1200 sabzi bechkar mile”.')}
              </p>
              <div className="flex flex-wrap gap-2 pt-1">
                {(places.includes('attendance') ? ['Sab aayi hain', 'Do hazaar bank mein jama kiye', 'Meri bachat batao']
                  : ['Meri bachat batao', 'Mera loan dikhao', 'Yojanaayein kholo']).map((hint) => (
                  <button
                    key={hint}
                    type="button"
                    disabled={busy}
                    onClick={() => void ask(hint)}
                    className="min-h-11 rounded-full border border-line bg-sage/45 px-3.5 py-1.5 text-[0.9375rem] font-medium text-primary-deep transition hover:bg-sage disabled:opacity-50"
                  >
                    {tt(hint)}
                  </button>
                ))}
              </div>
              <p className="border-t border-line pt-2.5 text-[0.875rem] text-ink-soft">
                {tt('Paisa hamesha khaate se aata hai. Aapke “haan” ke bina kuch bhi darj nahi hota.')}
              </p>
            </div>
          )}

          {messages.map((m) =>
            m.role === 'her' ? (
              <div key={m.id} className="flex justify-end">
                <div className="max-w-[85%] rounded-[1.25rem] rounded-br-md bg-primary px-4 py-3 text-[1rem] text-surface shadow-[var(--shadow-card)]">
                  <span className="block text-[0.75rem] font-semibold uppercase tracking-wide text-sage">{tt('Maine suna')}</span>
                  <p lang="hi" className="mt-0.5 font-medium">{m.line.show}</p>
                </div>
              </div>
            ) : (
              <div
                key={m.id}
                className="max-w-[92%] space-y-3 rounded-[1.25rem] rounded-tl-md border border-line bg-surface px-4 py-3.5 shadow-[var(--shadow-card)]"
              >
                <p className="text-[1.0625rem] font-semibold leading-snug text-ink">{m.line.show}</p>

                {m.pending && (
                  <div className="space-y-3 rounded-2xl border-2 border-turmeric bg-turmeric-soft/60 p-4">
                    <div className="flex items-center justify-between gap-2">
                      <p className="text-[1rem] font-bold text-ink">{tt(PENDING_TITLE[m.pending.kind])}</p>
                      <span className="inline-flex items-center gap-1 rounded-full bg-turmeric px-2.5 py-0.5 text-[0.8125rem] font-semibold text-ink">
                        <Hourglass className="size-3.5" aria-hidden /> {tt('Haan baaki')}
                      </span>
                    </div>
                    <p className="text-[0.875rem] text-ink-soft">{tt('Kuch bhi aapke “haan” se pehle darj nahi hota.')}</p>
                    {m.pending.decided ? (
                      <p className="inline-flex items-center gap-1.5 rounded-full bg-in-soft px-3 py-1 text-[0.9375rem] font-semibold text-in">
                        {['kept', 'submitted'].includes(m.pending.decided) ? (
                          <><Check className="size-4" aria-hidden /> {tt('Jud gaya')}</>
                        ) : (
                          tt('Radd kiya gaya')
                        )}
                      </p>
                    ) : (
                      <div className="grid grid-cols-2 gap-2.5">
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => { listener?.abort(); void answer(m.pending!, { decision: 'yes' }, 1) }}
                          className="flex min-h-[3.25rem] items-center justify-center gap-1.5 rounded-xl bg-primary px-3 text-[1rem] font-semibold text-surface shadow-[var(--shadow-card)] hover:bg-primary-deep disabled:opacity-50"
                        >
                          <Check className="size-5" aria-hidden /> {tt('Haan')}
                        </button>
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => { listener?.abort(); void answer(m.pending!, { decision: 'no' }, 1) }}
                          className="flex min-h-[3.25rem] items-center justify-center gap-1.5 rounded-xl border border-line bg-surface px-3 text-[1rem] font-semibold text-out hover:bg-out-soft disabled:opacity-50"
                        >
                          <X className="size-5" aria-hidden /> {tt('Radd')}
                        </button>
                      </div>
                    )}
                  </div>
                )}

                {m.by && (
                  <div className="flex flex-wrap items-center gap-2 border-t border-line pt-2 text-[0.8125rem]">
                    {m.by === 'gemini' && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-sage px-2.5 py-0.5 font-semibold text-primary-deep">
                        <Bot className="size-3.5" aria-hidden /> {tt('Gemini')}
                      </span>
                    )}
                    {m.by === 'fallback' && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-in-soft px-2.5 py-0.5 font-semibold text-in">
                        <Zap className="size-3.5" aria-hidden /> {tt('Khaate se')}
                      </span>
                    )}
                    {m.by === 'offline' && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-turmeric-soft px-2.5 py-0.5 font-semibold text-ink">
                        <WifiOff className="size-3.5" aria-hidden /> {tt('Phone ne samjha')}
                      </span>
                    )}
                    {m.line.speak && (
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => void speak(m.line).then(() => setStatus('idle'))}
                        aria-label={tt('Phir se sunaiye')}
                        className="ml-auto inline-flex min-h-9 items-center gap-1 rounded-full px-2.5 font-semibold text-primary hover:bg-sage/50 disabled:opacity-50"
                      >
                        <Volume2 className="size-4" aria-hidden />
                        <span>{tt('Suniye')}</span>
                      </button>
                    )}
                  </div>
                )}
              </div>
            ),
          )}

          {status === 'thinking' && (
            <div className="flex items-center gap-3 rounded-2xl border border-line bg-surface px-4 py-3 text-[1rem] text-ink-soft">
              <LoaderCircle className="size-5 shrink-0 animate-spin text-primary" aria-hidden />
              <span>{tt('Samajh rahi hoon…')}</span>
            </div>
          )}

          {status === 'speaking' && (
            <div className="flex items-center gap-3 rounded-2xl border border-primary/30 bg-sage/50 px-4 py-3 text-[1rem] font-medium text-primary-deep">
              <Volume2 className="size-5 shrink-0" aria-hidden />
              <span>{tt('Sakhi bol rahi hai…')}</span>
            </div>
          )}

          {micIssue && !canListen && (
            <p className="rounded-2xl border border-turmeric/50 bg-turmeric-soft px-4 py-3 text-[0.9375rem] text-ink">
              {tt(micIssue)}
            </p>
          )}
        </div>

        <footer className="space-y-2.5 border-t border-line bg-surface px-4 py-3.5 pb-[calc(0.875rem+env(safe-area-inset-bottom))]">
          {micBusy && (
            <p className="rounded-xl bg-turmeric-soft px-3 py-2 text-[0.875rem] text-ink">
              {tt('Mic abhi baari ya recording mein laga hai. Likh kar poochhiye.')}
            </p>
          )}
          <div className="flex items-center gap-2">
            {status === 'listening' ? (
              <button
                type="button"
                onClick={stopListening}
                aria-label={tt('Sun rahi hai, rokne ke liye dabaiye')}
                className="relative flex size-12 shrink-0 items-center justify-center rounded-full bg-out text-surface shadow-[var(--shadow-card)]"
              >
                <CircleStop className="size-5" aria-hidden />
              </button>
            ) : (
              <button
                type="button"
                onClick={() => void listen()}
                disabled={!canListen || busy}
                aria-label={tt('Sakhi se boliye')}
                className="relative flex size-12 shrink-0 items-center justify-center rounded-full bg-primary text-surface shadow-[var(--shadow-mic)] transition hover:bg-primary-deep disabled:bg-sage disabled:text-ink-soft disabled:shadow-none"
              >
                {status === 'thinking' ? (
                  <LoaderCircle className="size-5 animate-spin" aria-hidden />
                ) : status === 'speaking' ? (
                  <Volume2 className="size-5" aria-hidden />
                ) : canListen ? (
                  <Mic className="size-5" aria-hidden />
                ) : (
                  <MicOff className="size-5" aria-hidden />
                )}
              </button>
            )}
            <form
              className="flex min-w-0 flex-1 gap-2"
              onSubmit={(e) => {
                e.preventDefault()
                if (typed.trim() && !busy) {
                  void ask(typed)
                  setTyped('')
                }
              }}
            >
              <input
                lang="hi"
                value={typed}
                onChange={(e) => setTyped(e.target.value)}
                placeholder={tt('Likhiye…')}
                aria-label={tt('Sakhi ke liye sawaal likhiye')}
                className="min-h-12 min-w-0 flex-1 rounded-[0.875rem] border border-line bg-ivory px-3 py-2.5 text-[1rem] text-ink placeholder:text-ink-soft/75 focus:border-primary focus:bg-surface focus:outline-none"
              />
              <button
                type="submit"
                disabled={!typed.trim() || busy}
                aria-label={tt('Bhejiye')}
                className="inline-flex min-h-12 shrink-0 items-center gap-1.5 rounded-[0.875rem] bg-primary px-3.5 text-[0.9375rem] font-semibold text-surface hover:bg-primary-deep disabled:opacity-50"
              >
                <Send className="size-4" aria-hidden />
                <span>{tt('Bhejiye')}</span>
              </button>
            </form>
          </div>
        </footer>
      </aside>
    </div>
  )
}
