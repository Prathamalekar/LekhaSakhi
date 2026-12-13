// Closing the meeting & cash count (section 5): expected cash total, voice/typed/note-counter count,
// difference explanation, closing question, and hand-off to Seal.
import {
  ArrowLeft,
  BookOpen,
  Bot,
  CircleCheck,
  CircleStop,
  Coins,
  House,
  MessageSquareText,
  Mic,
  RotateCcw,
  Scale,
  Stamp,
  TriangleAlert,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { AppShell, PageTitle } from '../../components/AppShell'
import { MicButton } from '../../components/MicButton'
import { NoteCounter } from '../../components/NoteCounter'
import { ProposalsPanel } from '../../components/ProposalsPanel'
import { SpokenLine } from '../../components/SpokenLine'
import { TryWithoutMic } from '../../components/TryWithoutMic'
import { Badge, Button, Card, ErrorNote, inputClass, rupees, type BadgeTone } from '../../components/ui'
import { afterCount, counted as notesCounted, notesTotal } from '../../flow/cashCount'
import { LISTEN_MS, MIC_DELAY_MS, type Status } from '../../flow/states'
import * as meetingStore from '../../store/meeting'
import type { Alternative, CashCount, Group, NoteCounts, Source, Summary as SummaryData } from '../../store/types'
import { ApiError } from '../../store/types'
import { chime } from '../../voice/chime'
import type { Listener, Speaker } from '../../voice/types'
import { t as tt } from '../../i18n'

const STATUS: Record<string, [string, BadgeTone]> = {
  confirmed: ['Ho gaya ✓', 'green'],
  pending: ['Adhoora', 'primary'],
  waiting: ['Baaki', 'stone'],
  recheck: ['Dobara dekhein', 'amber'],
  absent: ['Nahi aayi', 'stone'],
}

export function Summary({
  summary,
  group,
  listener,
  speaker,
  demoHelper,
  onCounted,
  onBack,
  onLedger,
  onHome,
  onSeal,
  closing,
  onClosingQuestion,
  onStopClosing,
  onTypeClosing,
  onNotes,
}: {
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
    <AppShell
      groupName={group.name}
      meetingBar={{
        back: !closed ? { label: tt('Wapas'), onClick: onBack } : { label: tt('Home'), onClick: onHome },
        next: closed && summary.meeting.status !== 'sealed'
          ? { label: tt('Muhar lagaiye'), icon: Stamp, onClick: onSeal }
          : undefined,
      }}
    >
      <PageTitle title={tt('Nakad ka milaan')} subtitle={tt('Baithak · {0}', summary.meeting.date)} />

      <SpokenLine line={line} speaking={status === 'speaking'} />

      {pending.length > 0 && !closed && (
        <p className="flex items-start gap-2.5 rounded-2xl border border-turmeric/60 bg-turmeric-soft p-4 text-[1rem] text-ink">
          <TriangleAlert className="mt-0.5 size-5 shrink-0" aria-hidden />
          <span>{pending.map((m) => m.name_roman).join(', ')}{tt(': entry pakki nahi hui, isliye ginti mein nahi hai.')}</span>
        </p>
      )}

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
        <Card className="overflow-x-auto">
          <table className="w-full text-left text-[1rem]">
            <thead className="text-[0.875rem] uppercase tracking-wide text-ink-soft">
              <tr>
                <th className="pb-2.5">{tt('Didi')}</th>
                <th className="pb-2.5 text-right">{tt('Bachat')}</th>
                <th className="pb-2.5 text-right">{tt('Kisht')}</th>
                <th className="pb-2.5 text-right">{tt('Jurmana')}</th>
                <th className="pb-2.5 pl-3">{tt('Sthiti')}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {present.map((m) => {
                const [label, tone] = STATUS[m.status] ?? [m.status, 'stone' as const]
                const flagged = result?.recheck_member_ids.includes(m.member_id)
                return (
                  <tr key={m.member_id} className={flagged ? 'bg-turmeric-soft/50' : ''}>
                    <td className="py-2.5 font-semibold text-ink">{m.name_roman}</td>
                    <td className="text-right tabular-nums text-ink">{rupees(m.savings)}</td>
                    <td className="text-right tabular-nums text-ink">{rupees(m.repayment)}</td>
                    <td className="text-right tabular-nums text-ink">{rupees(m.fine)}</td>
                    <td className="pl-3">
                      <Badge tone={flagged ? 'amber' : tone}>{flagged ? tt('Dobara dekhein') : tt(label)}</Badge>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </Card>

        <div className="space-y-4">
          <div className="rounded-[1.25rem] bg-primary p-6 text-surface shadow-[var(--shadow-card)]">
            <p className="text-[0.9375rem] text-sage">{tt('Hona chahiye (kul nakad)')}</p>
            <p className="mt-1 text-[2.5rem] font-bold leading-none tabular-nums">{rupees(summary.expected_cash)}</p>
          </div>

          {result && (result.matches ? (
            <div className="animate-pop rounded-[1.25rem] border-2 border-in bg-in-soft p-5 text-in">
              <p className="flex items-center gap-2 text-[1.5rem] font-bold">
                <CircleCheck className="size-7 shrink-0" aria-hidden /> {tt('Hisaab mil gaya')}
              </p>
              <p className="mt-1 text-[1.0625rem] text-ink">
                {tt('Gina:')} <b className="tabular-nums">{rupees(result.counted)}</b>.{result.closed ? tt(' Meeting band ho gayi.') : ''}
              </p>
            </div>
          ) : (
            <div className="animate-pop rounded-[1.25rem] border-2 border-turmeric bg-turmeric-soft p-5 text-ink">
              <p className="flex items-center gap-2 text-[1.375rem] font-bold">
                <Scale className="size-6 shrink-0" aria-hidden />
                <span>{tt('Antar')} {rupees(Math.abs(result.difference))} {result.difference > 0 ? tt('kam') : tt('zyada')}</span>
              </p>
              <p className="mt-1 text-[1rem]">
                {tt('Hona chahiye')} <b className="tabular-nums">{rupees(result.expected)}</b>{tt(', gina')} <b className="tabular-nums">{rupees(result.counted)}</b>.
                {result.explained ? tt(' Kaaran likh liya.') : ''}{result.closed ? tt(' Meeting band ho gayi.') : ''}
              </p>
              {result.recheck_member_ids.length > 0 && (
                <p className="mt-1.5 text-[1rem]">
                  {tt('Dobara dekhein:')} <b>{result.recheck_member_ids.map((id) => names.get(id)).join(', ')}</b> {tt('(inki entry badli gayi thi)')}
                </p>
              )}
            </div>
          ))}

          {next === 'reason' && !closed && (
            <Card className="space-y-3 border-turmeric">
              <p className="text-[1.0625rem] font-semibold text-ink">{tt('Antar kyun hai? Kaaran boliye ya likhiye, ya phir se giniye.')}</p>
              <form className="flex flex-col gap-2.5" onSubmit={(e) => { e.preventDefault(); if (reason.trim()) void count(last.current.counted, last.current.notes, reason.trim()) }}>
                <input
                  lang="hi"
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  disabled={busy}
                  placeholder={tt('Jaise: das rupaye ka sikka gir gaya')}
                  className={inputClass}
                />
                <div className="flex flex-wrap gap-2">
                  {listener && <Button kind="secondary" icon={Mic} disabled={busy} onClick={() => void sayReason()}>{tt('Boliye')}</Button>}
                  <Button kind="accent" type="submit" disabled={busy || !reason.trim()}>{tt('Kaaran ke saath band karein')}</Button>
                </div>
              </form>
            </Card>
          )}

          {next === 'decide' && !closed && (
            <Card className="space-y-3 border-primary/40 bg-sage/40">
              <p className="text-[1rem] text-ink">{tt('Nakad gin liya. Neeche ke prastaav par padadhikari faisla karein, phir baithak band hogi.')}</p>
              <Button
                kind="secondary"
                icon={RotateCcw}
                disabled={busy}
                onClick={() => void count(last.current.counted, last.current.notes, result?.explained ? reason.trim() : '')}
              >
                {tt('Phir se milaaiye')}
              </Button>
            </Card>
          )}

          {closed && summary.meeting.status !== 'sealed' && (
            <Button kind="accent" icon={Stamp} className="w-full min-h-[3.75rem] text-[1.125rem]" onClick={onSeal}>
              {tt('Muhar lagaiye (teenon ka angootha)')}
            </Button>
          )}

          <ErrorNote>{note}</ErrorNote>

          {!closed && next !== 'decide' && (
            <Card className="space-y-4">
              <MicButton status={status} disabled={!listener} prompt={tt('Gini hui rakam boliye')} onClick={() => void listen()} />
              {heard && (
                <p className="rounded-xl bg-ivory px-3.5 py-2 text-center text-[1.0625rem] text-ink">
                  {tt('Maine suna:')} <span lang="hi" className="font-semibold">“{heard}”</span>
                </p>
              )}
              <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (typedOk) void count(Number(typed.trim())) }}>
                <input
                  inputMode="numeric"
                  pattern="[0-9]*"
                  value={typed}
                  onChange={(e) => setTyped(e.target.value)}
                  disabled={busy}
                  placeholder={tt('Gini hui rakam (₹)')}
                  className={`${inputClass} min-w-0 flex-1 text-[1.375rem] font-bold tabular-nums`}
                />
                <Button type="submit" disabled={busy || !typedOk}>{tt('Milaaiye')}</Button>
              </form>
              <details className="rounded-2xl border border-line bg-ivory p-3.5">
                <summary className="flex cursor-pointer items-center gap-2 text-[1.0625rem] font-semibold text-ink">
                  <Coins className="size-5 text-primary" aria-hidden /> {tt('Note ginkar milaaiye')}
                </summary>
                <div className="mt-3.5 space-y-3">
                  <NoteCounter notes={notes} onChange={setNotes} disabled={busy} />
                  <Button className="w-full" disabled={busy || noteTotal === 0} onClick={() => void count(noteTotal, notesCounted(notes))}>
                    {rupees(noteTotal)} {tt('se milaaiye')}
                  </Button>
                </div>
              </details>
            </Card>
          )}
        </div>
      </div>

      {!closed && (
        <ProposalsPanel
          meetingId={meetingId}
          speaker={speaker}
          refreshKey={proposalsKey}
          skip={['meeting_open', 'meeting_seal']}
          onDecided={() => setProposalsKey((k) => k + 1)}
        />
      )}

      {!closed && (demoHelper || !listener) && (
        <TryWithoutMic expect="cash_count" disabled={busy} onSend={(t) => void understand([{ text: t, confidence: 0 }], 'keypad')} />
      )}

      {result && (
        <Card className="space-y-3 border-primary/30">
          <h2 className="flex items-center gap-2 text-[1.25rem] font-semibold text-ink">
            <MessageSquareText className="size-5 text-primary" aria-hidden /> {tt('Aaj ki koi aur baat?')}
          </h2>
          <p className="text-[0.9375rem] text-ink-soft">{tt('Faisle, naye loan ki maang, ya koi samasya. Yeh baithak ke notes mein jaayegi.')}</p>
          {closing.active && (
            <div className="flex items-center gap-3 rounded-2xl border border-turmeric bg-turmeric-soft p-3.5 text-ink">
              <span className="size-3 shrink-0 animate-pulse rounded-full bg-out" />
              <p className="flex-1 text-[1rem]" lang="hi">
                {closing.interim ? `“${closing.interim}”` : tt('Sun rahi hoon… (60 second tak)')}
              </p>
              <Button kind="secondary" icon={CircleStop} onClick={onStopClosing}>{tt('Bas, ho gaya')}</Button>
            </div>
          )}
          {closing.saved.length > 0 && (
            <ul className="space-y-1 text-[1rem] text-ink">
              {closing.saved.map((t, i) => <li key={i} lang="hi">• {t}</li>)}
            </ul>
          )}
          <form
            className="flex gap-2"
            onSubmit={(e) => {
              e.preventDefault()
              if (closingTyped.trim()) { void onTypeClosing(closingTyped.trim()); setClosingTyped('') }
            }}
          >
            <input
              lang="hi"
              value={closingTyped}
              onChange={(e) => setClosingTyped(e.target.value)}
              placeholder={tt('Ya yahan likhiye')}
              className={`${inputClass} min-w-0 flex-1`}
            />
            <Button kind="secondary" type="submit" disabled={!closingTyped.trim()}>{tt('Jodiye')}</Button>
          </form>
          <Button kind="accent" icon={Bot} className="w-full text-[1.125rem]" onClick={onNotes}>
            {tt('Baithak ke notes banaiye aur suniye')}
          </Button>
        </Card>
      )}

      <div className="flex flex-wrap gap-2.5">
        {!result && <Button kind="secondary" icon={Bot} onClick={onNotes}>{tt('Baithak ke notes banaiye')}</Button>}
        <Button kind="secondary" icon={BookOpen} onClick={onLedger}>{tt('Ledger aur CSV')}</Button>
        {!closed && result && !result.matches && (
          <Button kind="secondary" icon={ArrowLeft} onClick={onBack}>{tt('Member list par wapas')}</Button>
        )}
        {closed && <Button icon={House} onClick={onHome}>{tt('Home')}</Button>}
      </div>
    </AppShell>
  )
}
