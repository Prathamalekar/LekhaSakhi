// Meeting notes: Gemini (or the template) drafts, the app reads each section aloud, the group says haan,
// or fixes one item by voice or tap. Nothing is approved until the final "haan".
import { ArrowLeft, Bot, Check, FileJson, FileText, Pencil, PlayCircle, RefreshCw, SkipForward, Square, Trash2, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { SaveFile } from '../../components/SaveFile'
import * as meetingStore from '../../store/meeting'
import { ApiError } from '../../store/types'
import type { Id, NotesOut, Phrases } from '../../store/types'
import { AppShell, PageTitle } from '../../components/AppShell'
import { MicButton } from '../../components/MicButton'
import { NoteCard } from '../../components/NoteCard'
import { SpokenLine } from '../../components/SpokenLine'
import { Badge, Button, Card, ErrorNote, inputClass, rupees } from '../../components/ui'
import { phrase } from '../../flow/machine'
import { useNotesFlow } from '../../flow/useNotesFlow'
import type { Listener, Speaker } from '../../voice/types'

export function NotesScreen({ meetingId, groupName, phrases, listener, speaker, fresh, onBack }: {
  meetingId: Id
  groupName: string
  phrases: Phrases
  listener: Listener | null
  speaker: Speaker
  fresh: boolean              // straight from closing the meeting: draft and start reading aloud
  onBack: () => void
}) {
  const [notes, setNotes] = useState<NotesOut | null>(null)
  const [version, setVersion] = useState(0)
  const [drafting, setDrafting] = useState(false)
  const [missing, setMissing] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [typed, setTyped] = useState('')
  const started = useRef(false)
  const { state, dispatch, interim } = useNotesFlow({ meetingId, phrases, listener, speaker, calls: meetingStore, autoplay: fresh, version })

  async function draft(force: boolean) {
    setDrafting(true)
    setError(null)
    const preparing = phrase(phrases, 'notes_preparing')
    void speaker.speak(preparing)               // "नोट्स तैयार हो रहे हैं"
    try {
      const out = await meetingStore.draftNotes(meetingId, force)
      speaker.cancel()
      if (out.line) await speaker.speak(out.line)   // "नोट्स साधारण तरीके से बनाए गए" when Gemini failed
      setNotes(out)
      setMissing(false)
      setVersion((v) => v + 1)
    } catch (err) {
      setError(err instanceof ApiError ? err.show : 'Notes nahi ban paaye.')
    } finally {
      setDrafting(false)
    }
  }

  useEffect(() => {
    if (started.current) return
    started.current = true
    if (fresh) void draft(false)
    else meetingStore.notes(meetingId).then(setNotes).catch((err) => {
      if (err instanceof ApiError && err.code === 'no_notes') setMissing(true)
      else setError('Notes nahi mil paaye.')
    })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Keep the header (status, drafted by) in step with what the read-back changed.
  useEffect(() => {
    if (state.approved || state.effect.kind === 'none') void meetingStore.notes(meetingId).then(setNotes).catch(() => {})
  }, [state.approved, state.seq, meetingId, state.effect.kind])

  const script = state.script
  const busy = state.status === 'speaking' || state.status === 'thinking'
  const reading = !['review', 'loading', 'done'].includes(state.mode)
  const yesNo = (state.mode === 'section' || state.mode === 'final') && !busy
  const n = notes?.notes
  const fromGemini = notes && notes.drafted_by !== 'template'

  return (
    <AppShell groupName={groupName}>
      <PageTitle title="Baithak ke notes" subtitle={n ? `${n.group_name} · ${n.date}` : undefined}
        actions={<>
          {reading && <Button kind="ghost" icon={Square} onClick={() => { speaker.cancel(); listener?.abort(); dispatch({ type: 'STOP' }) }}>Rokiye</Button>}
          <Button kind="ghost" icon={ArrowLeft} onClick={() => { speaker.cancel(); listener?.abort(); onBack() }}>Wapas</Button>
        </>} />

      {notes && (
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone={notes.status === 'approved' ? 'green' : 'amber'}>{notes.status === 'approved' ? 'Pakke (approved)' : `Draft v${notes.version}`}</Badge>
          <Badge tone={fromGemini ? 'sky' : 'stone'}><Bot className="size-4" aria-hidden /> {fromGemini ? `Gemini (${notes.drafted_by})` : 'Template (bina AI)'}</Badge>
          {notes.warnings.filter((w) => w !== 'gemini_key_not_set').map((w) => <Badge key={w} tone="rose">{w}</Badge>)}
        </div>
      )}

      <ErrorNote>{error ?? state.error}</ErrorNote>

      {drafting && (
        <Card className="flex items-center gap-4 animate-pulse">
          <RefreshCw className="size-6 animate-spin text-emerald-700" aria-hidden />
          <p className="text-lg">Notes taiyaar ho rahe hain… (Gemini ya template)</p>
        </Card>
      )}

      {missing && !drafting && (
        <Card className="flex flex-col items-center gap-4 py-10 text-center">
          <p className="text-lg text-stone-600">Is meeting ke notes abhi nahi bane.</p>
          <Button icon={Bot} onClick={() => void draft(false)}>Notes banaiye</Button>
        </Card>
      )}

      {n && (
        <div className="grid gap-3 sm:grid-cols-3">
          <Card className="sm:col-span-2">
            <p className="text-sm font-semibold uppercase tracking-wide text-stone-500">Paisa (ledger se, AI se nahi)</p>
            <p className="mt-1 text-lg">Bachat <b>{rupees(n.money_summary.savings)}</b> · Kisht <b>{rupees(n.money_summary.repayment)}</b>
              {' '}(byaaj {rupees(n.money_summary.interest)}, mool {rupees(n.money_summary.principal)}) · Jurmana <b>{rupees(n.money_summary.fine)}</b></p>
            <p className="text-stone-600">Hona chahiye {rupees(n.money_summary.expected_cash)}
              {n.money_summary.counted_cash !== null ? ` · gina ${rupees(n.money_summary.counted_cash)} · antar ${rupees(n.money_summary.difference)}` : ' · ginti nahi hui'}</p>
          </Card>
          <Card>
            <p className="text-sm font-semibold uppercase tracking-wide text-stone-500">Haazri</p>
            <p className="mt-1 text-lg"><b>{n.attendance.present.length}</b> aayi · {n.attendance.absent.length} nahi aayi</p>
            <p className="truncate text-sm text-stone-500">{n.attendance.present.join(', ')}</p>
          </Card>
          {n.summary_en && (
            <Card className="sm:col-span-3">
              <p className="text-sm font-semibold uppercase tracking-wide text-stone-500">Summary (English, for officials)</p>
              <p className="mt-1 text-stone-700">{n.summary_en}</p>
            </Card>
          )}
        </div>
      )}

      {reading && <SpokenLine line={state.line} speaking={state.status === 'speaking'} />}

      {reading && (
        <div className="flex flex-col items-center gap-3">
          <MicButton status={state.status === 'waiting' ? 'waiting' : state.status} disabled={!listener}
            onClick={() => dispatch({ type: 'LISTEN_AGAIN' })} />
          {(interim || state.heard) && <p className="text-xl text-stone-700">Suna: <span lang="hi" className="font-semibold">“{interim || state.heard}”</span></p>}
        </div>
      )}

      {yesNo && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
          <Button kind="yes" icon={Check} className="py-5 text-2xl" onClick={() => dispatch({ type: 'TAP_YES' })}>Haan</Button>
          <Button kind="no" icon={X} className="py-5 text-2xl" onClick={() => dispatch({ type: 'TAP_NO' })}>Nahi</Button>
          {state.mode === 'section' && <Button kind="secondary" icon={SkipForward} className="col-span-2 sm:col-span-1" onClick={() => dispatch({ type: 'TAP_SKIP' })}>Aage (skip)</Button>}
        </div>
      )}

      {state.mode === 'which_item' && !busy && <p className="text-center text-lg text-stone-600">Neeche galat baat par tap kijiye, ya number boliye.</p>}

      {state.mode === 'remove_or_correct' && !busy && (
        <div className="grid grid-cols-2 gap-3">
          <Button kind="danger" icon={Trash2} className="py-5" onClick={() => dispatch({ type: 'TAP_ACTION', action: 'remove' })}>Hataiye</Button>
          <Button kind="secondary" icon={Pencil} className="py-5" onClick={() => dispatch({ type: 'TAP_ACTION', action: 'correct' })}>Sahi kariye</Button>
        </div>
      )}

      {state.mode === 'correct_text' && (
        <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (typed.trim()) { dispatch({ type: 'TYPED', text: typed }); setTyped('') } }}>
          <input lang="hi" value={typed} onChange={(e) => setTyped(e.target.value)} disabled={state.status === 'thinking'}
            placeholder="Sahi baat boliye ya likhiye" className={`${inputClass} min-w-0 flex-1`} />
          <Button type="submit" disabled={!typed.trim() || state.status === 'thinking'}>Badliye</Button>
        </form>
      )}

      {script && (
        <div className="grid gap-4 lg:grid-cols-2">
          {script.sections.length === 0 && <Card className="text-stone-500 lg:col-span-2">Koi baat nahi mili. Sirf paisa aur haazri notes mein hai.</Card>}
          {script.sections.map((section, i) => (
            <NoteCard key={section.key} section={section}
              active={reading && i === state.index && ['section', 'which_item', 'remove_or_correct', 'correct_text'].includes(state.mode)}
              pickable={(state.mode === 'which_item' || state.mode === 'section') && i === state.index && !busy}
              chosen={i === state.index ? state.item : null}
              onPick={(num) => dispatch({ type: 'TAP_ITEM', number: num })} />
          ))}
        </div>
      )}

      {!reading && notes && (
        <div className="flex flex-wrap gap-3">
          {notes.status === 'draft' && script && (
            <Button kind="accent" icon={PlayCircle} className="py-4 text-xl" onClick={() => dispatch({ type: 'START_READING' })}>Padh kar sunaiye aur pakka kariye</Button>
          )}
          <SaveFile load={() => meetingStore.exportNotes(meetingId, 'md')} name="notes.md" className="inline-flex items-center gap-2 rounded-2xl bg-white px-5 py-3 text-lg font-semibold text-stone-800 shadow-sm ring-1 ring-stone-200 hover:bg-stone-50">
            <FileText className="size-5" aria-hidden /> Notes (Markdown)
          </SaveFile>
          <SaveFile load={() => meetingStore.exportNotes(meetingId, 'json')} name="notes.json" className="inline-flex items-center gap-2 rounded-2xl bg-white px-5 py-3 text-lg font-semibold text-stone-800 shadow-sm ring-1 ring-stone-200 hover:bg-stone-50">
            <FileJson className="size-5" aria-hidden /> JSON
          </SaveFile>
          <Button kind="ghost" icon={RefreshCw} disabled={drafting} onClick={() => {
            if (window.confirm('Naya draft banayein? Ise phir se pakka karna hoga.')) void draft(true)
          }}>Naya draft</Button>
        </div>
      )}
    </AppShell>
  )
}
