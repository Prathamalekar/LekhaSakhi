// Meeting notes: Gemini or template drafts, read aloud section by section, approved only on final "haan".
import { Bot, Check, FileJson, FileText, Pencil, PlayCircle, RefreshCw, SkipForward, Square, Trash2, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { AppShell, PageTitle } from '../../components/AppShell'
import { ConfirmDialog } from '../../components/ConfirmDialog'
import { MicButton } from '../../components/MicButton'
import { NoteCard } from '../../components/NoteCard'
import { SaveFile } from '../../components/SaveFile'
import { SpokenLine } from '../../components/SpokenLine'
import { Badge, Button, Card, ErrorNote, inputClass, rupees } from '../../components/ui'
import { phrase } from '../../flow/machine'
import { useNotesFlow } from '../../flow/useNotesFlow'
import * as meetingStore from '../../store/meeting'
import type { Id, NotesOut, Phrases } from '../../store/types'
import { ApiError } from '../../store/types'
import type { Listener, Speaker } from '../../voice/types'
import { t as tt } from '../../i18n'

export function NotesScreen({ meetingId, groupName, phrases, listener, speaker, fresh, onBack }: {
  meetingId: Id
  groupName: string
  phrases: Phrases
  listener: Listener | null
  speaker: Speaker
  fresh: boolean
  onBack: () => void
}) {
  const [notes, setNotes] = useState<NotesOut | null>(null)
  const [version, setVersion] = useState(0)
  const [drafting, setDrafting] = useState(false)
  const [missing, setMissing] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [typed, setTyped] = useState('')
  const [confirmRedraft, setConfirmRedraft] = useState(false)
  const started = useRef(false)
  const { state, dispatch, interim } = useNotesFlow({ meetingId, phrases, listener, speaker, calls: meetingStore, autoplay: fresh, version })

  async function draft(force: boolean) {
    setDrafting(true)
    setError(null)
    const preparing = phrase(phrases, 'notes_preparing')
    void speaker.speak(preparing)
    try {
      const out = await meetingStore.draftNotes(meetingId, force)
      speaker.cancel()
      if (out.line) await speaker.speak(out.line)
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
    <AppShell
      groupName={groupName}
      meetingBar={{
        back: { label: tt('Wapas'), onClick: () => { speaker.cancel(); listener?.abort(); onBack() } },
        next: reading
          ? { label: tt('Rokiye'), icon: Square, onClick: () => { speaker.cancel(); listener?.abort(); dispatch({ type: 'STOP' }) } }
          : undefined,
      }}
    >
      <PageTitle
        title={tt('Baithak ke notes')}
        subtitle={n ? `${n.group_name} · ${n.date}` : undefined}
      />

      {notes && (
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone={notes.status === 'approved' ? 'green' : 'amber'}>
            {notes.status === 'approved' ? tt('Pakke (approved)') : tt('Draft v{0}', notes.version)}
          </Badge>
          <Badge tone={fromGemini ? 'primary' : 'stone'}>
            <Bot className="size-4" aria-hidden /> {fromGemini ? tt('Gemini ({0})', notes.drafted_by) : tt('Template (bina AI)')}
          </Badge>
          {notes.warnings.filter((w) => w !== 'gemini_key_not_set').map((w) => (
            <Badge key={w} tone="rose">{w}</Badge>
          ))}
        </div>
      )}

      <ErrorNote>{error ?? state.error}</ErrorNote>

      {drafting && (
        <Card className="flex items-center gap-3.5">
          <RefreshCw className="size-6 shrink-0 animate-spin text-primary" aria-hidden />
          <p className="text-[1rem] font-medium text-ink">{tt('Notes taiyaar ho rahe hain… (Gemini ya template)')}</p>
        </Card>
      )}

      {missing && !drafting && (
        <Card className="flex flex-col items-center gap-4 py-10 text-center">
          <p className="text-[1.0625rem] text-ink-soft">{tt('Is meeting ke notes abhi nahi bane.')}</p>
          <Button icon={Bot} onClick={() => void draft(false)}>{tt('Notes banaiye')}</Button>
        </Card>
      )}

      {n && (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <Card className="sm:col-span-2 space-y-1">
            <p className="text-[0.8125rem] font-semibold uppercase tracking-wide text-ink-soft">{tt('Paisa (ledger se, AI se nahi)')}</p>
            <p className="text-[1.0625rem] text-ink">
              {tt('Bachat')} <b className="tabular-nums">{rupees(n.money_summary.savings)}</b> {tt('· Kisht')} <b className="tabular-nums">{rupees(n.money_summary.repayment)}</b>
              {' '}{tt('(byaaj')} {rupees(n.money_summary.interest)}{tt(', mool')} {rupees(n.money_summary.principal)}{tt(') · Jurmana')} <b className="tabular-nums">{rupees(n.money_summary.fine)}</b>
            </p>
            <p className="text-[0.9375rem] text-ink-soft">
              {tt('Hona chahiye')} {rupees(n.money_summary.expected_cash)}
              {n.money_summary.counted_cash !== null
                ? tt(' · gina {0} · antar {1}', rupees(n.money_summary.counted_cash), rupees(n.money_summary.difference))
                : tt(' · ginti nahi hui')}
            </p>
          </Card>
          <Card className="space-y-1">
            <p className="text-[0.8125rem] font-semibold uppercase tracking-wide text-ink-soft">{tt('Haazri')}</p>
            <p className="text-[1.0625rem] text-ink"><b>{n.attendance.present.length}</b> {tt('aayi ·')} {n.attendance.absent.length} {tt('nahi aayi')}</p>
            <p className="truncate text-[0.875rem] text-ink-soft">{n.attendance.present.join(', ')}</p>
          </Card>
          {n.summary_en && (
            <Card className="sm:col-span-3 space-y-1">
              <p className="text-[0.8125rem] font-semibold uppercase tracking-wide text-ink-soft">{tt('Summary (English, for officials)')}</p>
              <p className="text-[1rem] text-ink">{n.summary_en}</p>
            </Card>
          )}
        </div>
      )}

      {reading && <SpokenLine line={state.line} speaking={state.status === 'speaking'} />}

      {reading && (
        <Card className="flex flex-col items-center gap-3">
          <MicButton
            status={state.status === 'waiting' ? 'waiting' : state.status}
            disabled={!listener}
            prompt={tt('“Haan”, “Nahi” ya number boliye')}
            onClick={() => dispatch({ type: 'LISTEN_AGAIN' })}
          />
          {(interim || state.heard) && (
            <p className="text-[1.125rem] text-ink">
              {tt('Maine suna:')} <span lang="hi" className="font-semibold">“{interim || state.heard}”</span>
            </p>
          )}
        </Card>
      )}

      {yesNo && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
          <Button kind="yes" icon={Check} className="min-h-[3.75rem] text-[1.25rem]" onClick={() => dispatch({ type: 'TAP_YES' })}>{tt('Haan')}</Button>
          <Button kind="no" icon={X} className="min-h-[3.75rem] text-[1.25rem]" onClick={() => dispatch({ type: 'TAP_NO' })}>{tt('Nahi')}</Button>
          {state.mode === 'section' && (
            <Button kind="secondary" icon={SkipForward} className="col-span-2 sm:col-span-1" onClick={() => dispatch({ type: 'TAP_SKIP' })}>
              {tt('Aage (skip)')}
            </Button>
          )}
        </div>
      )}

      {state.mode === 'which_item' && !busy && (
        <p className="text-center text-[1.0625rem] font-medium text-ink-soft">{tt('Neeche galat baat par tap kijiye, ya number boliye.')}</p>
      )}

      {state.mode === 'remove_or_correct' && !busy && (
        <div className="grid grid-cols-2 gap-3">
          <Button kind="danger" icon={Trash2} className="min-h-[3.5rem]" onClick={() => dispatch({ type: 'TAP_ACTION', action: 'remove' })}>{tt('Hataiye')}</Button>
          <Button kind="secondary" icon={Pencil} className="min-h-[3.5rem]" onClick={() => dispatch({ type: 'TAP_ACTION', action: 'correct' })}>{tt('Sahi kariye')}</Button>
        </div>
      )}

      {state.mode === 'correct_text' && (
        <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (typed.trim()) { dispatch({ type: 'TYPED', text: typed }); setTyped('') } }}>
          <input
            lang="hi"
            value={typed}
            onChange={(e) => setTyped(e.target.value)}
            disabled={state.status === 'thinking'}
            placeholder={tt('Sahi baat boliye ya likhiye')}
            className={`${inputClass} min-w-0 flex-1`}
          />
          <Button type="submit" disabled={!typed.trim() || state.status === 'thinking'}>{tt('Badliye')}</Button>
        </form>
      )}

      {script && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {script.sections.length === 0 && (
            <Card className="text-ink-soft lg:col-span-2">{tt('Koi baat nahi mili. Sirf paisa aur haazri notes mein hai.')}</Card>
          )}
          {script.sections.map((section, i) => (
            <NoteCard
              key={section.key}
              section={section}
              active={reading && i === state.index && ['section', 'which_item', 'remove_or_correct', 'correct_text'].includes(state.mode)}
              pickable={(state.mode === 'which_item' || state.mode === 'section') && i === state.index && !busy}
              chosen={i === state.index ? state.item : null}
              onPick={(num) => dispatch({ type: 'TAP_ITEM', number: num })}
            />
          ))}
        </div>
      )}

      {!reading && notes && (
        <div className="flex flex-wrap gap-2.5">
          {notes.status === 'draft' && script && (
            <Button kind="accent" icon={PlayCircle} className="min-h-[3.5rem] text-[1.125rem]" onClick={() => dispatch({ type: 'START_READING' })}>
              {tt('Padh kar sunaiye aur pakka kariye')}
            </Button>
          )}
          <SaveFile
            load={() => meetingStore.exportNotes(meetingId, 'md')}
            name="notes.md"
            className="inline-flex min-h-[3.25rem] items-center gap-2 rounded-2xl border border-line bg-surface px-5 py-3 text-[1rem] font-semibold text-ink shadow-[var(--shadow-card)] hover:bg-sage/40"
          >
            <FileText className="size-5 text-primary" aria-hidden /> {tt('Notes (Markdown)')}
          </SaveFile>
          <SaveFile
            load={() => meetingStore.exportNotes(meetingId, 'json')}
            name="notes.json"
            className="inline-flex min-h-[3.25rem] items-center gap-2 rounded-2xl border border-line bg-surface px-5 py-3 text-[1rem] font-semibold text-ink shadow-[var(--shadow-card)] hover:bg-sage/40"
          >
            <FileJson className="size-5 text-primary" aria-hidden /> {tt('JSON')}
          </SaveFile>
          <Button kind="ghost" icon={RefreshCw} disabled={drafting} onClick={() => setConfirmRedraft(true)}>
            {tt('Naya draft')}
          </Button>
        </div>
      )}

      <ConfirmDialog
        open={confirmRedraft}
        title={tt('Naya draft banayein?')}
        message="Naya notes draft banega aur ise phir se padh kar 'haan' se pakka karna hoga."
        confirmLabel={tt('Haan, naya draft')}
        cancelLabel={tt('Rehne dijiye')}
        onConfirm={() => { setConfirmRedraft(false); void draft(true) }}
        onCancel={() => setConfirmRedraft(false)}
      />
    </AppShell>
  )
}
