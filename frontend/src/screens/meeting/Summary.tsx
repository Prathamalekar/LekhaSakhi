// Closing the meeting: say the expected total, then the treasurer counts (by voice, a typed total, or
// the note counter) and the server compares. A difference needs its reason; waiting proposals must be
// decided; then the meeting closes and the seal comes next.
// Listen or speak, never both: the mic is aborted before each sentence and opens MIC_DELAY_MS after it.
import { useEffect, useRef, useState } from 'react'
import * as meetingStore from '../../store/meeting'
import { ApiError } from '../../store/types'
import type { Alternative, CashCount, Group, NoteCounts, Source, Summary as SummaryData } from '../../store/types'
import { ArrowLeft, BookOpen, Bot, CircleCheck, CircleStop, Coins, House, Mic, MessageSquareText, RotateCcw, Scale, Stamp, TriangleAlert } from 'lucide-react'
import { AppShell, PageTitle } from '../../components/AppShell'
import { MicButton } from '../../components/MicButton'
import { NoteCounter } from '../../components/NoteCounter'
import { ProposalsPanel } from '../../components/ProposalsPanel'
import { SpokenLine } from '../../components/SpokenLine'
import { TryWithoutMic } from '../../components/TryWithoutMic'
import { Badge, Button, Card, ErrorNote, inputClass, rupees } from '../../components/ui'
import { afterCount, counted as notesCounted, notesTotal } from '../../flow/cashCount'
import { LISTEN_MS, MIC_DELAY_MS, type Status } from '../../flow/states'
import { chime } from '../../voice/chime'
import type { Listener, Speaker } from '../../voice/types'

const STATUS: Record<string, [string, 'green' | 'sky' | 'stone' | 'amber']> = {
  confirmed: ['Ho gaya ✓', 'green'], pending: ['Adhoora', 'sky'], waiting: ['Baaki', 'stone'],
  recheck: ['Dobara dekhein', 'amber'], absent: ['Nahi aayi', 'stone'],
}

export function Summary({ summary, group, listener, speaker, demoHelper, onCounted, onBack, onLedger, onHome, onSeal,
  closing, onClosingQuestion, onStopClosing, onTypeClosing, onNotes }: {
  summary: SummaryData
  group: Group
  listener: Listener | null
  speaker: Speaker
  demoHelper: boolean
  onCounted: (result: CashCount) => void
  onBack: () => void
  onLedger: () => void
  onHome: () => void
  onSeal: () => void
  closing: { active: boolean; interim: string; saved: string[] }
  onClosingQuestion: () => Promise<void>
  onStopClosing: () => void
  onTypeClosing: (text: string) => Promise<void>
  onNotes: () => void
}) {
  const asked = useRef(false)
  const [closingTyped, setClosingTyped] = useState('')
  const meetingId = summary.meeting.id
  const [status, setStatus] = useState<Status>('waiting')
  const [line, setLine] = useState(summary.line)
  const [heard, setHeard] = useState('')
  const [typed, setTyped] = useState('')
  const [note, setNote] = useState<string | null>(null)
  const [result, setResult] = useState<CashCount | null>(null)
  const [notes, setNotes] = useState<NoteCounts>({})
  const [reason, setReason] = useState('')
  const last = useRef<{ counted: number; notes?: NoteCounts }>({ counted: 0 })
  const [proposalsKey, setProposalsKey] = useState(0)
  const alive = useRef(true)

  useEffect(() => {
    alive.current = true
    if (summary.meeting.status === 'open') void say(summary.line, true)
    return () => { alive.current = false; listener?.abort(); speaker.cancel() }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  async function say(l: SummaryData['line'], thenListen: boolean) {
    listener?.abort()
    setLine(l)
    setStatus('speaking')
    await speaker.speak(l)
    if (!alive.current) return
    if (thenListen && listener) await listen()
    else setStatus('waiting')
  }

  async function listen() {
    if (!listener) return
    setNote(null)
    setStatus('listening')
    await new Promise((r) => setTimeout(r, MIC_DELAY_MS))
    const out = await listener.listen({ timeoutMs: LISTEN_MS.cash_count, onInterim: (t) => alive.current && setHeard(t) })
    if (!alive.current) return
    if (out.kind === 'heard') return understand(out.alternatives, 'browser')
    setStatus('waiting')
    setNote(out.kind === 'silence' ? 'Kuch suna nahi. Mic dabakar dobara boliye, ya rakam likhiye.' : `Mic nahi chala (${out.error}). Rakam likhiye.`)
  }

  async function understand(alternatives: Alternative[], source: Source) {
    setHeard(alternatives[0]?.text ?? '')
    setStatus('thinking')
    try {
      const out = await meetingStore.understand({ meeting_id: meetingId, member_id: null, expect: 'cash_count', alternatives, source })
      if (!alive.current) return
      if (typeof out.answer === 'number') return count(out.answer)
      setStatus('waiting')
      setNote('Rakam samajh nahi aayi. Dobara boliye, jaise "नौ सौ पचास", ya likhiye.')
      if (out.line) await say(out.line, false)
    } catch (err) {
      setStatus('waiting')
      setNote(err instanceof ApiError ? err.show : 'Server se baat nahi ho paayi.')
    }
  }

  /** Send the count: a total, the note counter's notes (or both), and why it differs if it does. */
  async function count(counted: number, counted_notes?: NoteCounts, why = '') {
    setStatus('thinking')
    last.current = { counted, notes: counted_notes }
    try {
      const res = await meetingStore.countCash(meetingId, { counted, notes: counted_notes, reason: why })
      if (!alive.current) return
      setResult(res)
      onCounted(res)
      chime(res.matches || res.explained ? 'ok' : 'error')
      await say(res.line, false)
      // Always ask once after the cash check: "आज की कोई और बात?" and listen for up to 60 seconds.
      if (alive.current && !asked.current) {
        asked.current = true
        await onClosingQuestion()
      }
    } catch (err) {
      setStatus('waiting')
      setNote(err instanceof ApiError ? err.show : 'Server se baat nahi ho paayi.')
    }
  }

  async function sayReason() {
    if (!listener) return
    listener.abort()
    speaker.cancel()
    setStatus('listening')
    await new Promise((r) => setTimeout(r, MIC_DELAY_MS))
    const out = await listener.listen({ timeoutMs: LISTEN_MS.cash_count, onInterim: (t) => alive.current && setReason(t) })
    if (!alive.current) return
    setStatus('waiting')
    if (out.kind === 'heard') setReason(out.alternatives[0]?.text ?? '')
  }

  const present = summary.members.filter((m) => m.status !== 'absent')
  const pending = present.filter((m) => m.status === 'pending' || m.status === 'waiting')
  const names = new Map(group.members.map((m) => [m.id, m.name_roman]))
  const closed = Boolean(result?.closed) || summary.meeting.status === 'closed' || summary.meeting.status === 'sealed'
  const next = result ? afterCount(result) : null
  const busy = status === 'speaking' || status === 'thinking' || status === 'listening'
  const typedOk = /^\d+$/.test(typed.trim())
  const noteTotal = notesTotal(notes)

  return (
    <AppShell groupName={group.name}>
      <PageTitle title="Nakad ka milaan" subtitle={`Meeting · ${summary.meeting.date}`}
        actions={!closed ? <Button kind="ghost" icon={ArrowLeft} onClick={onBack}>Wapas</Button> : undefined} />

      <SpokenLine line={line} speaking={status === 'speaking'} />

      {pending.length > 0 && !closed && (
        <p className="flex items-start gap-2 rounded-2xl bg-amber-50 p-4 text-amber-950 ring-1 ring-amber-200">
          <TriangleAlert className="mt-0.5 size-5 shrink-0 text-amber-600" aria-hidden />
          {pending.map((m) => m.name_roman).join(', ')}: entry pakki nahi hui, isliye ginti mein nahi hai.
        </p>
      )}

      <div className="grid gap-5 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
        <Card className="overflow-x-auto">
          <table className="w-full text-left text-lg">
            <thead className="text-sm uppercase tracking-wide text-stone-500">
              <tr><th className="pb-2">Didi</th><th className="pb-2 text-right">Bachat</th><th className="pb-2 text-right">Kisht</th><th className="pb-2 text-right">Jurmana</th><th className="pb-2 pl-3">Sthiti</th></tr>
            </thead>
            <tbody>
              {present.map((m) => {
                const [label, tone] = STATUS[m.status] ?? [m.status, 'stone']
                const flagged = result?.recheck_member_ids.includes(m.member_id)
                return (
                  <tr key={m.member_id} className={`border-t border-stone-100 ${flagged ? 'bg-amber-50' : ''}`}>
                    <td className="py-2.5 font-semibold">{m.name_roman}</td>
                    <td className="text-right tabular-nums">{rupees(m.savings)}</td>
                    <td className="text-right tabular-nums">{rupees(m.repayment)}</td>
                    <td className="text-right tabular-nums">{rupees(m.fine)}</td>
                    <td className="pl-3"><Badge tone={flagged ? 'amber' : tone}>{flagged ? 'Dobara dekhein' : label}</Badge></td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </Card>

        <div className="space-y-4">
          <div className="rounded-3xl bg-gradient-to-br from-emerald-700 to-teal-900 p-6 text-white shadow-xl">
            <p className="text-emerald-100">Hona chahiye</p>
            <p className="text-5xl font-black tabular-nums">{rupees(summary.expected_cash)}</p>
          </div>

          {result && (result.matches ? (
            <div className="animate-pop rounded-3xl bg-emerald-50 p-6 text-emerald-950 ring-2 ring-emerald-400">
              <p className="flex items-center gap-2 text-3xl font-bold"><CircleCheck className="size-8 text-emerald-600" aria-hidden /> Hisaab mil gaya</p>
              <p className="mt-1 text-lg">Gina: {rupees(result.counted)}.{result.closed ? ' Meeting band ho gayi.' : ''}</p>
            </div>
          ) : (
            <div className="animate-pop rounded-3xl bg-amber-50 p-6 text-amber-950 ring-2 ring-amber-400">
              <p className="flex items-center gap-2 text-2xl font-bold"><Scale className="size-7 text-amber-600" aria-hidden />
                <span>Antar {rupees(Math.abs(result.difference))} {result.difference > 0 ? 'kam' : 'zyada'}</span></p>
              <p className="mt-1 text-lg">Hona chahiye {rupees(result.expected)}, gina {rupees(result.counted)}.
                {result.explained ? ' Kaaran likh liya.' : ''}{result.closed ? ' Meeting band ho gayi.' : ''}</p>
              {result.recheck_member_ids.length > 0 && (
                <p className="mt-1 text-lg">Dobara dekhein: <b>{result.recheck_member_ids.map((id) => names.get(id)).join(', ')}</b> (inki entry badli gayi thi)</p>
              )}
            </div>
          ))}

          {next === 'reason' && !closed && (
            <Card className="space-y-3 ring-amber-200">
              <p className="text-lg font-semibold">Antar kyun hai? Kaaran boliye ya likhiye, ya phir se giniye.</p>
              <form className="flex flex-col gap-2" onSubmit={(e) => { e.preventDefault(); if (reason.trim()) void count(last.current.counted, last.current.notes, reason.trim()) }}>
                <input lang="hi" value={reason} onChange={(e) => setReason(e.target.value)} disabled={busy}
                  placeholder="Jaise: das rupaye ka sikka gir gaya" className={inputClass} />
                <div className="flex flex-wrap gap-2">
                  {listener && <Button kind="secondary" icon={Mic} disabled={busy} onClick={() => void sayReason()}>Boliye</Button>}
                  <Button kind="accent" type="submit" disabled={busy || !reason.trim()}>Kaaran ke saath band karein</Button>
                </div>
              </form>
            </Card>
          )}

          {next === 'decide' && !closed && (
            <Card className="space-y-3 ring-sky-200">
              <p className="text-lg">Nakad gin liya. Neeche ke prastaav par padadhikari faisla karein, phir baithak band hogi.</p>
              <Button kind="secondary" icon={RotateCcw} disabled={busy}
                onClick={() => void count(last.current.counted, last.current.notes, result?.explained ? reason.trim() : '')}>Phir se milaaiye</Button>
            </Card>
          )}

          {closed && summary.meeting.status !== 'sealed' && (
            <Button kind="accent" icon={Stamp} className="w-full py-5 text-xl" onClick={onSeal}>Muhar lagaiye (teenon ka angootha)</Button>
          )}

          <ErrorNote>{note}</ErrorNote>

          {!closed && next !== 'decide' && (
            <Card className="space-y-4">
              <MicButton status={status} disabled={!listener} onClick={() => void listen()} />
              {heard && <p className="text-center text-xl text-stone-700">Suna: <span lang="hi" className="font-semibold">“{heard}”</span></p>}
              <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (typedOk) void count(Number(typed.trim())) }}>
                <input inputMode="numeric" pattern="[0-9]*" value={typed} onChange={(e) => setTyped(e.target.value)} disabled={busy}
                  placeholder="Gini hui rakam (₹)" className={`${inputClass} min-w-0 flex-1 text-2xl tabular-nums`} />
                <Button type="submit" disabled={busy || !typedOk}>Milaaiye</Button>
              </form>
              <details className="rounded-2xl bg-stone-50 p-3 ring-1 ring-stone-200">
                <summary className="flex cursor-pointer items-center gap-2 text-lg font-semibold"><Coins className="size-5 text-amber-600" aria-hidden /> Note ginkar milaaiye</summary>
                <div className="mt-3 space-y-3">
                  <NoteCounter notes={notes} onChange={setNotes} disabled={busy} />
                  <Button className="w-full" disabled={busy || noteTotal === 0}
                    onClick={() => void count(noteTotal, notesCounted(notes))}>{rupees(noteTotal)} se milaaiye</Button>
                </div>
              </details>
            </Card>
          )}
        </div>
      </div>

      {!closed && <ProposalsPanel meetingId={meetingId} speaker={speaker} refreshKey={proposalsKey}
        skip={['meeting_open', 'meeting_seal']}
        onDecided={() => setProposalsKey((k) => k + 1)} />}

      {!closed && (demoHelper || !listener) && (
        <TryWithoutMic expect="cash_count" disabled={busy} onSend={(t) => void understand([{ text: t, confidence: 0 }], 'keypad')} />
      )}

      {result && (
        <Card className="space-y-3 ring-violet-200">
          <h2 className="flex items-center gap-2 text-xl font-bold"><MessageSquareText className="size-5 text-violet-700" aria-hidden /> Aaj ki koi aur baat?</h2>
          <p className="text-stone-600">Faisle, naye loan ki maang, ya koi samasya. Yeh baithak ke notes mein jaayegi.</p>
          {closing.active && (
            <div className="flex items-center gap-3 rounded-2xl bg-rose-50 p-3 text-rose-900 ring-1 ring-rose-200">
              <span className="size-3 animate-pulse rounded-full bg-rose-600" />
              <p className="flex-1" lang="hi">{closing.interim ? `“${closing.interim}”` : 'Sun rahi hoon… (60 second tak)'}</p>
              <Button kind="secondary" icon={CircleStop} onClick={onStopClosing}>Bas, ho gaya</Button>
            </div>
          )}
          {closing.saved.length > 0 && (
            <ul className="space-y-1 text-stone-700">{closing.saved.map((t, i) => <li key={i} lang="hi">• {t}</li>)}</ul>
          )}
          <form className="flex gap-2" onSubmit={(e) => {
            e.preventDefault()
            if (closingTyped.trim()) { void onTypeClosing(closingTyped.trim()); setClosingTyped('') }
          }}>
            <input lang="hi" value={closingTyped} onChange={(e) => setClosingTyped(e.target.value)}
              placeholder="Ya yahan likhiye" className={`${inputClass} min-w-0 flex-1`} />
            <Button kind="secondary" type="submit" disabled={!closingTyped.trim()}>Jodiye</Button>
          </form>
          <Button kind="accent" icon={Bot} className="w-full py-4 text-xl" onClick={onNotes}>Baithak ke notes banaiye aur suniye</Button>
        </Card>
      )}

      <div className="flex flex-wrap gap-3">
        {!result && <Button kind="secondary" icon={Bot} onClick={onNotes}>Baithak ke notes banaiye</Button>}
        <Button kind="secondary" icon={BookOpen} onClick={onLedger}>Ledger aur CSV</Button>
        {!closed && result && !result.matches && <Button kind="secondary" icon={ArrowLeft} onClick={onBack}>Member list par wapas</Button>}
        {closed && <Button icon={House} onClick={onHome}>Home</Button>}
      </div>
    </AppShell>
  )
}
