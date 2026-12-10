// "LekhaSakhi se poochhiye": ask by voice (or typing) about balances, today's money, who hasn't paid,
// or the meeting notes. Push-to-talk, listen or speak never both, every answer spoken in Hindi.
import { ArrowRight, Bot, Check, HandCoins, LoaderCircle, Mic, MicOff, PiggyBank, Send, Sparkles, Undo2, Volume2, X, Zap } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import * as assistant from '../store/assistant'
import { ApiError } from '../store/types'
import type { PendingAction } from '../store/types'
import { rupees } from './ui'
import { MIC_DELAY_MS } from '../flow/states'
import { getAssistant, setAssistant, useAssistant, type ChatMessage } from '../voice/assistantStore'

type Status = 'idle' | 'listening' | 'thinking' | 'speaking'

const TOOL_LABEL: Record<string, string> = {
  member_balance: 'Sadasya ka hisaab', meeting_totals: 'Aaj ka jama', member_paid_today: 'Aaj ka bhugtaan',
  who_has_not_paid: 'Kiska baaki', group_overview: 'Samooh', meeting_notes: 'Baithak ke notes', cannot_answer: 'Madad',
  group_fund: 'Samooh ka khaata', meeting_summary: 'Baithak ka saar', propose_loan: 'Loan dena', propose_withdrawal: 'Bachat wapas', propose_deposit: 'Bachat jodna',
}

const ACTION_LOOK = {
  loan: { title: 'Loan samooh ke paise se', icon: HandCoins, tone: 'from-amber-50 to-orange-50 ring-amber-300' },
  withdrawal: { title: 'Bachat wapas', icon: Undo2, tone: 'from-sky-50 to-indigo-50 ring-sky-300' },
  deposit: { title: 'Bachat mein jodna', icon: PiggyBank, tone: 'from-emerald-50 to-teal-50 ring-emerald-300' },
} as const

export function AssistantDock() {
  const env = useAssistant()
  const [status, setStatus] = useState<Status>('idle')
  const [interim, setInterim] = useState('')
  const [typed, setTyped] = useState('')
  const [note, setNote] = useState<string | null>(null)
  const scroller = useRef<HTMLDivElement>(null)

  useEffect(() => { scroller.current?.scrollTo({ top: scroller.current.scrollHeight, behavior: 'smooth' }) }, [env.messages.length, interim])

  if (!env.enabled) return null
  const canListen = Boolean(env.listener) && !env.micBusy
  const busy = status !== 'idle'
  const name = env.sampleName ?? 'Sunita'
  const chips = [`${name} का कितना जमा है?`, 'आज कितना जमा हुआ?', 'किसने अभी नहीं दिया?', 'समूह के खाते में कितने पैसे हैं?',
    `${name} को 200 का लोन दो सबके पैसे से`, 'आज की बैठक का सारांश बताओ']

  function push(message: Omit<ChatMessage, 'id'>) {
    const messages = getAssistant().messages
    setAssistant({ messages: [...messages, { ...message, id: (messages.at(-1)?.id ?? 0) + 1 }] })
  }

  async function ask(question: string, alternatives: string[] = []) {
    if (!question.trim()) return
    setNote(null)
    push({ role: 'user', text: question.trim() })
    setStatus('thinking')
    try {
      const out = await assistant.ask({ question: question.trim(), alternatives, meeting_id: getAssistant().meetingId,
        context_member_id: getAssistant().contextMemberId })
      push({ role: 'sakhi', text: out.answer.show, answer: out })
      if (out.member_id) setAssistant({ contextMemberId: out.member_id })
      setStatus('speaking')
      env.listener?.abort()                       // never listen while speaking
      await env.speaker?.speak(out.answer)
      if (out.pending_action) {                   // a money move: listen for haan / nahi right away
        await listenForDecision(out.pending_action, 1)
        return
      }
    } catch (err) {
      push({ role: 'sakhi', text: err instanceof ApiError ? err.show : 'Server se baat nahi ho paayi.' })
    } finally {
      setStatus('idle')
    }
  }

  /** Nothing moves until "haan". The reply goes to the server, which checks the ledger again. */
  async function decide(action: PendingAction, body: { text?: string; alternatives?: string[]; decision?: 'yes' | 'no' }, attempt: number) {
    setStatus('thinking')
    try {
      const res = await assistant.answerAction(action.id, body)
      if (res.result !== 'unclear') {
        setAssistant({ messages: getAssistant().messages.map((m) =>
          m.answer?.pending_action?.id === action.id ? { ...m, decided: res.result } : m) })
      }
      push({ role: 'sakhi', text: res.answer.show })
      if (res.result === 'submitted') getAssistant().onMoneyChanged?.()   // it now waits for fingerprints
      setStatus('speaking')
      env.listener?.abort()
      await env.speaker?.speak(res.answer)
      if (res.result === 'unclear' && attempt < 2) {
        await listenForDecision(action, attempt + 1)
        return
      }
    } catch (err) {
      push({ role: 'sakhi', text: err instanceof ApiError ? err.show : 'Server se baat nahi ho paayi.' })
    }
    setStatus('idle')
  }

  async function listenForDecision(action: PendingAction, attempt: number) {
    if (!env.listener || env.micBusy) {
      setStatus('idle')
      return                                      // the Haan / Nahi buttons on the card still work
    }
    setStatus('listening')
    await new Promise((r) => setTimeout(r, MIC_DELAY_MS))
    const heard = await env.listener.listen({ timeoutMs: 5000, onInterim: setInterim })
    setInterim('')
    if (heard.kind === 'heard') {
      const [top, ...rest] = heard.alternatives
      push({ role: 'user', text: top.text })
      await decide(action, { text: top.text, alternatives: rest.map((a) => a.text) }, attempt)
    } else {
      setStatus('idle')
      setNote('Haan ya Nahi dabaiye, ya mic dabakar boliye.')
    }
  }

  async function listen() {
    if (!env.listener || busy) return
    env.speaker?.cancel()
    setNote(null)
    setStatus('listening')
    await new Promise((r) => setTimeout(r, MIC_DELAY_MS))
    const heard = await env.listener.listen({ timeoutMs: 8000, onInterim: setInterim })
    setInterim('')
    if (heard.kind === 'heard') {
      const [top, ...rest] = heard.alternatives
      await ask(top.text, rest.map((a) => a.text))
    } else {
      setStatus('idle')
      setNote(heard.kind === 'silence' ? 'Kuch suna nahi. Mic dabakar dobara poochhiye.' : `Mic nahi chala (${heard.error}).`)
    }
  }

  function close() {
    env.listener?.abort()
    env.speaker?.cancel()
    setStatus('idle')
    setAssistant({ open: false })
  }

  if (!env.open) {
    return (
      <button type="button" onClick={() => setAssistant({ open: true })} aria-label="LekhaSakhi se poochhiye"
        className="fixed bottom-24 right-4 z-30 flex animate-pop items-center gap-2 rounded-full bg-gradient-to-br from-violet-600 via-fuchsia-600 to-emerald-600 py-3 pl-3 pr-5 text-white shadow-xl shadow-violet-900/30 transition hover:scale-105 sm:bottom-6 sm:right-6">
        <span className="relative flex size-10 items-center justify-center rounded-full bg-white/20">
          <span className="absolute inset-0 animate-ring rounded-full bg-white/30" />
          <Sparkles className="relative size-5" aria-hidden />
        </span>
        <span className="text-left leading-tight"><b className="block">LekhaSakhi</b><span className="text-sm text-white/80">se poochhiye</span></span>
      </button>
    )
  }

  return (
    <div className="fixed inset-0 z-40 flex items-end justify-end bg-stone-900/30 backdrop-blur-[2px] sm:items-stretch" onClick={close}>
      <aside onClick={(e) => e.stopPropagation()} aria-label="LekhaSakhi assistant"
        className="flex h-[85vh] w-full animate-fade-up flex-col overflow-hidden rounded-t-3xl bg-[#fbf7ef] shadow-2xl sm:h-full sm:w-[440px] sm:rounded-none sm:rounded-l-3xl">
        <header className="flex items-center gap-3 bg-gradient-to-r from-violet-700 via-fuchsia-700 to-emerald-700 px-5 py-4 text-white">
          <span className="flex size-11 items-center justify-center rounded-2xl bg-white/20 text-xl font-black">ले</span>
          <div className="flex-1 leading-tight">
            <p className="text-lg font-bold">LekhaSakhi</p>
            <p className="text-sm text-white/80">
              {status === 'listening' ? 'Sun rahi hoon…' : status === 'thinking' ? 'Soch rahi hoon…' : status === 'speaking' ? 'Bol rahi hoon…' : 'Hisaab aur baithak ke baare mein poochhiye'}
            </p>
          </div>
          <button type="button" onClick={close} aria-label="Band karein" className="rounded-full p-2 hover:bg-white/15"><X className="size-5" /></button>
        </header>

        <div ref={scroller} className="flex-1 space-y-3 overflow-y-auto px-4 py-4">
          {env.messages.length === 0 && (
            <div className="animate-fade-up space-y-3 rounded-3xl bg-white p-4 shadow-sm ring-1 ring-stone-200">
              <p className="text-lg"><b>Namaste!</b> Main LekhaSakhi hoon. Mic dabakar Hindi mein poochhiye.</p>
              <p className="text-sm text-stone-500">Paisa hamesha ledger se aata hai, AI se nahi.</p>
              <div className="flex flex-wrap gap-2">
                {chips.map((c) => (
                  <button key={c} type="button" lang="hi" disabled={busy} onClick={() => void ask(c)}
                    className="rounded-full bg-violet-50 px-3 py-1.5 text-violet-900 ring-1 ring-violet-200 transition hover:bg-violet-100 disabled:opacity-50">{c}</button>
                ))}
              </div>
            </div>
          )}
          {env.messages.map((m) => m.role === 'user' ? (
            <div key={m.id} className="flex justify-end">
              <p lang="hi" className="max-w-[85%] animate-pop rounded-3xl rounded-br-md bg-emerald-700 px-4 py-2.5 text-lg text-white shadow">{m.text}</p>
            </div>
          ) : (
            <div key={m.id} className="flex gap-2">
              <span className="mt-1 flex size-8 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-violet-500 to-emerald-600 text-sm font-black text-white">ले</span>
              <div className="max-w-[85%] animate-pop rounded-3xl rounded-tl-md bg-white px-4 py-3 shadow-sm ring-1 ring-stone-200">
                <p className="text-lg font-semibold text-stone-900">{m.text}</p>
                {m.answer && <p lang="hi" className="mt-1 text-stone-500">{m.answer.answer.speak}</p>}
                {m.answer?.pending_action && (() => {
                  const a = m.answer.pending_action
                  const look = ACTION_LOOK[a.kind]
                  const Icon = look.icon
                  return (
                    <div className={`mt-3 space-y-2 rounded-2xl bg-gradient-to-br p-3 ring-2 ${look.tone}`}>
                      <p className="flex items-center gap-2 font-bold text-stone-900"><Icon className="size-5" aria-hidden /> {look.title}</p>
                      <p className="text-2xl font-black tabular-nums">{a.member} · {rupees(a.amount)}</p>
                      <p className="flex items-center gap-1.5 text-stone-700">Samooh ka khaata {rupees(a.fund_before)} <ArrowRight className="size-4" aria-hidden /> <b>{rupees(a.fund_after)}</b></p>
                      <p className="text-sm text-stone-600">{a.kind === 'loan' ? `${a.member} ka baaki loan: ${rupees(a.loan_after)}` : `${a.member} ki bachat: ${rupees(a.savings_after)}`}</p>
                      {m.decided ? (
                        <p className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-sm font-semibold ${m.decided === 'submitted' ? 'bg-amber-500 text-white' : 'bg-stone-200 text-stone-700'}`}>
                          {m.decided === 'submitted' ? <><Check className="size-4" aria-hidden /> Padadhikari ke angoothe ka intezaar</> : m.decided === 'cancelled' ? 'Radd kiya' : 'Nahi ho saka'}
                        </p>
                      ) : (
                        <div className="grid grid-cols-2 gap-2 pt-1">
                          <button type="button" disabled={status === 'thinking'} onClick={() => { env.listener?.abort(); void decide(a, { decision: 'yes' }, 1) }}
                            className="rounded-xl bg-emerald-600 py-2.5 text-lg font-bold text-white shadow hover:bg-emerald-700 disabled:opacity-50">Haan ✓</button>
                          <button type="button" disabled={status === 'thinking'} onClick={() => { env.listener?.abort(); void decide(a, { decision: 'no' }, 1) }}
                            className="rounded-xl bg-rose-600 py-2.5 text-lg font-bold text-white shadow hover:bg-rose-700 disabled:opacity-50">Nahi ✗</button>
                        </div>
                      )}
                    </div>
                  )
                })()}
                {m.answer && (
                  <div className="mt-2 flex flex-wrap items-center gap-1.5 text-xs">
                    {m.answer.via === 'rules'
                      ? <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2 py-0.5 font-semibold text-emerald-800"><Zap className="size-3" aria-hidden /> Rules · 0 tokens</span>
                      : m.answer.via === 'gemini'
                        ? <span className="inline-flex items-center gap-1 rounded-full bg-sky-100 px-2 py-0.5 font-semibold text-sky-800"><Bot className="size-3" aria-hidden /> Gemini · {m.answer.model}</span>
                        : <span className="rounded-full bg-amber-100 px-2 py-0.5 font-semibold text-amber-900">Gemini busy</span>}
                    <span className="rounded-full bg-stone-100 px-2 py-0.5 text-stone-600">{TOOL_LABEL[m.answer.tool] ?? m.answer.tool}</span>
                    <button type="button" disabled={busy} onClick={() => { env.listener?.abort(); void env.speaker?.speak(m.answer!.answer) }}
                      className="ml-auto rounded-full p-1 text-stone-500 hover:bg-stone-100" aria-label="Phir se sunaiye"><Volume2 className="size-4" /></button>
                  </div>
                )}
              </div>
            </div>
          ))}
          {interim && <p lang="hi" className="text-right text-lg italic text-stone-500">“{interim}”</p>}
          {status === 'thinking' && <p className="flex items-center gap-2 text-stone-500"><LoaderCircle className="size-4 animate-spin" /> Soch rahi hoon…</p>}
        </div>

        <footer className="space-y-3 border-t border-stone-200 bg-white px-4 py-4">
          {note && <p className="text-sm text-rose-700">{note}</p>}
          {env.micBusy && <p className="text-sm text-amber-800">Mic abhi recording ya baari mein laga hai. Likh kar poochhiye.</p>}
          <div className="flex items-center gap-3">
            <button type="button" onClick={() => void listen()} disabled={!canListen || busy} aria-label="Bolkar poochhiye"
              className={`relative flex size-16 shrink-0 items-center justify-center rounded-full text-white shadow-lg transition
                ${status === 'listening' ? 'bg-rose-600' : status === 'speaking' ? 'bg-sky-600' : 'bg-gradient-to-br from-violet-600 to-emerald-600 hover:scale-105'}
                disabled:cursor-not-allowed disabled:opacity-60`}>
              {status === 'listening' && <span className="absolute inset-0 animate-ring rounded-full bg-rose-400" />}
              {canListen ? <Mic className="relative size-7" aria-hidden /> : <MicOff className="relative size-7" aria-hidden />}
            </button>
            <form className="flex flex-1 gap-2" onSubmit={(e) => { e.preventDefault(); if (typed.trim() && !busy) { void ask(typed); setTyped('') } }}>
              <input lang="hi" value={typed} onChange={(e) => setTyped(e.target.value)} placeholder="Ya likh kar poochhiye…"
                className="min-w-0 flex-1 rounded-2xl border border-stone-300 px-3 py-3 text-lg outline-none focus:border-violet-500 focus:ring-4 focus:ring-violet-500/15" />
              <button type="submit" disabled={!typed.trim() || busy} aria-label="Bhejiye"
                className="rounded-2xl bg-violet-700 px-4 text-white transition hover:bg-violet-800 disabled:opacity-50"><Send className="size-5" /></button>
            </form>
          </div>
        </footer>
      </aside>
    </div>
  )
}
