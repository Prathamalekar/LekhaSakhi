// Closing the meeting: say the expected total, listen for the treasurer's count, compare on the server.
// Listen or speak, never both: the mic is aborted before each sentence and opens MIC_DELAY_MS after it.
import { useEffect, useRef, useState } from 'react'
import { api, ApiError } from '../api/client'
import type { Alternative, CashCount, Group, Source, Summary as SummaryData } from '../api/types'
import { MicButton } from '../components/MicButton'
import { SpokenLine } from '../components/SpokenLine'
import { TryWithoutMic } from '../components/TryWithoutMic'
import { Button, rupees } from '../components/ui'
import { LISTEN_MS, MIC_DELAY_MS, type Status } from '../flow/states'
import { chime } from '../voice/chime'
import type { Listener, Speaker } from '../voice/types'

const STATUS_LABEL: Record<string, string> = {
  confirmed: 'Ho gaya ✓', pending: 'Adhoora', waiting: 'Baaki', recheck: 'Dobara dekhein', absent: 'Nahi aayi',
}

export function Summary({ summary, group, listener, speaker, demoHelper, onCounted, onBack, onLedger, onHome }: {
  summary: SummaryData
  group: Group
  listener: Listener | null
  speaker: Speaker
  demoHelper: boolean
  onCounted: (result: CashCount) => void
  onBack: () => void
  onLedger: () => void
  onHome: () => void
}) {
  const meetingId = summary.meeting.id
  const [status, setStatus] = useState<Status>('waiting')
  const [line, setLine] = useState(summary.line)
  const [heard, setHeard] = useState('')
  const [typed, setTyped] = useState('')
  const [note, setNote] = useState<string | null>(null)
  const [result, setResult] = useState<CashCount | null>(null)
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
      const out = await api.understand({ meeting_id: meetingId, member_id: null, expect: 'cash_count', alternatives, source })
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

  async function count(counted: number) {
    setStatus('thinking')
    try {
      const res = await api.cashCount(meetingId, counted)
      if (!alive.current) return
      setResult(res)
      onCounted(res)
      chime(res.matches ? 'ok' : 'error')
      await say(res.line, false)
    } catch (err) {
      setStatus('waiting')
      setNote(err instanceof ApiError ? err.show : 'Server se baat nahi ho paayi.')
    }
  }

  const present = summary.members.filter((m) => m.status !== 'absent')
  const pending = present.filter((m) => m.status === 'pending' || m.status === 'waiting')
  const names = new Map(group.members.map((m) => [m.id, m.name_roman]))
  const closed = result?.matches || summary.meeting.status === 'closed'
  const busy = status === 'speaking' || status === 'thinking' || status === 'listening'
  const typedOk = /^\d+$/.test(typed.trim())

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-5 p-6">
      <header className="flex items-center justify-between">
        <div>
          <p className="text-stone-500">{group.name} · {summary.meeting.date}</p>
          <h1 className="text-3xl font-bold">Meeting band · nakad ginti</h1>
        </div>
        {!closed && <Button kind="ghost" onClick={onBack}>← Wapas</Button>}
      </header>

      <SpokenLine line={line} speaking={status === 'speaking'} />

      {pending.length > 0 && !closed && (
        <p className="rounded-2xl bg-amber-100 p-4 text-amber-950">
          ⚠️ {pending.map((m) => m.name_roman).join(', ')}: entry pakki nahi hui, isliye ginti mein nahi hai.
        </p>
      )}

      <div className="rounded-3xl bg-white p-5 shadow-sm ring-1 ring-stone-200">
        <table className="w-full text-left text-lg">
          <thead className="text-sm uppercase text-stone-500">
            <tr><th className="py-1">Didi</th><th>Bachat</th><th>Kisht</th><th>Jurmana</th><th>Sthiti</th></tr>
          </thead>
          <tbody>
            {present.map((m) => (
              <tr key={m.member_id} className={`border-t border-stone-100 ${result?.recheck_member_ids.includes(m.member_id) ? 'bg-amber-50' : ''}`}>
                <td className="py-2 font-semibold">{m.name_roman}</td>
                <td className="tabular-nums">{rupees(m.savings)}</td>
                <td className="tabular-nums">{rupees(m.repayment)}</td>
                <td className="tabular-nums">{rupees(m.fine)}</td>
                <td className="text-sm">{STATUS_LABEL[m.status] ?? m.status}</td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr className="border-t-2 border-stone-300">
              <td className="py-2 text-xl font-bold">Hona chahiye</td>
              <td colSpan={4} className="text-right text-3xl font-bold tabular-nums">{rupees(summary.expected_cash)}</td>
            </tr>
          </tfoot>
        </table>
      </div>

      {result && (
        result.matches ? (
          <div className="rounded-3xl bg-emerald-100 p-5 text-emerald-950">
            <p className="text-3xl font-bold">Hisaab mil gaya ✓</p>
            <p className="mt-1 text-lg">Gina: {rupees(result.counted)}. Meeting band ho gayi.</p>
          </div>
        ) : (
          <div className="rounded-3xl bg-amber-100 p-5 text-amber-950">
            <p className="text-2xl font-bold">Antar {rupees(Math.abs(result.difference))} {result.difference > 0 ? 'kam' : 'zyada'}</p>
            <p className="mt-1 text-lg">Hona chahiye {rupees(result.expected)}, gina {rupees(result.counted)}.</p>
            {result.recheck_member_ids.length > 0 && (
              <p className="mt-1 text-lg">Dobara dekhein: <b>{result.recheck_member_ids.map((id) => names.get(id)).join(', ')}</b> (inki entry badli gayi thi)</p>
            )}
          </div>
        )
      )}

      {note && <p className="rounded-2xl bg-rose-100 p-4 text-lg text-rose-900">{note}</p>}

      {!closed && (
        <>
          <div className="flex flex-col items-center gap-2">
            <MicButton status={status} disabled={!listener} onClick={() => void listen()} />
            {heard && <p className="text-xl text-stone-700">Suna: <span lang="hi" className="font-semibold">“{heard}”</span></p>}
          </div>
          <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (typedOk) void count(Number(typed.trim())) }}>
            <input inputMode="numeric" pattern="[0-9]*" value={typed} onChange={(e) => setTyped(e.target.value)} disabled={busy}
              placeholder="Gini hui rakam (poore rupaye)" className="min-w-0 flex-1 rounded-xl border border-stone-300 px-3 py-3 text-2xl tabular-nums" />
            <Button disabled={busy || !typedOk} onClick={() => typedOk && void count(Number(typed.trim()))}>Milaaiye</Button>
          </form>
          {(demoHelper || !listener) && (
            <TryWithoutMic expect="cash_count" disabled={busy} onSend={(t) => void understand([{ text: t, confidence: 0 }], 'keypad')} />
          )}
        </>
      )}

      <div className="flex flex-wrap gap-3">
        <Button kind="secondary" onClick={onLedger}>📒 Ledger aur CSV</Button>
        {!closed && result && !result.matches && <Button kind="secondary" onClick={onBack}>Member list par wapas</Button>}
        {closed && <Button onClick={onHome}>Home</Button>}
      </div>
    </div>
  )
}
