// Connects the notes read-back machine to the listener, the speaker and the store.
// Listen or speak, never both: the mic is aborted before every sentence.
// The store's functions come in as `calls` (store/meeting), so flow/ itself does no I/O.
import { useEffect, useReducer, useState } from 'react'
import type { Alternative, Expect, Id, NotesOut, Phrases, Readback, Source, Understood } from '../store/types'
import { ApiError } from '../store/types'
import { chime } from '../voice/chime'
import type { Listener, Speaker } from '../voice/types'
import { initialNotes, reduceNotes, type NotesEvent } from './notesMachine'
import { MIC_DELAY_MS } from './states'

/** The store calls the notes read-back makes (store/meeting gives all of them). */
export interface NotesCalls {
  readback(meetingId: Id): Promise<Readback>
  understand(body: { meeting_id: Id; member_id?: Id | null; expect: Expect; alternatives: Alternative[]; source: Source }): Promise<Understood>
  approveSection(meetingId: Id, key: string): Promise<NotesOut>
  correctItem(meetingId: Id, itemId: string, action: 'remove' | 'replace', text?: string): Promise<unknown>
  approveNotes(meetingId: Id): Promise<NotesOut>
}

function failure(seq: number, err: unknown): NotesEvent {
  return { type: 'API_ERROR', seq, message: err instanceof ApiError ? err.show : 'Server se baat nahi ho paayi.' }
}

export function useNotesFlow({ meetingId, phrases, listener, speaker, calls, autoplay, version }: {
  meetingId: Id
  calls: NotesCalls
  phrases: Phrases
  listener: Listener | null
  speaker: Speaker
  autoplay: boolean
  version: number            // bump to reload (after drafting or redrafting)
}) {
  const [state, dispatch] = useReducer(reduceNotes, undefined, initialNotes)
  const [interim, setInterim] = useState('')

  useEffect(() => {
    let live = true
    calls.readback(meetingId)
      .then((script) => live && dispatch({ type: 'LOADED', script, phrases, autoplay }))
      .catch(() => { /* no notes yet: the screen drafts them first */ })
    return () => { live = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [meetingId, phrases, autoplay, version])

  useEffect(() => {
    const { effect, seq } = state
    let live = true
    const send = (e: NotesEvent) => { if (live) dispatch(e) }

    switch (effect.kind) {
      case 'speak':
        listener?.abort()
        if (effect.chime) chime(effect.chime)
        void speaker.speak(effect.line).then(() => send({ type: 'SPOKEN', seq }))
        return () => { live = false; speaker.cancel() }
      case 'listen': {
        if (!listener) {
          send({ type: 'LISTEN_FAILED', seq })
          return () => { live = false }
        }
        setInterim('')
        const timer = setTimeout(() => {
          void listener.listen({ timeoutMs: effect.timeoutMs, onInterim: (t) => live && setInterim(t) }).then((heard) => {
            if (heard.kind === 'heard') send({ type: 'HEARD', seq, alternatives: heard.alternatives })
            else if (heard.kind === 'silence') send({ type: 'SILENCE', seq })
            else send({ type: 'LISTEN_FAILED', seq })
          })
        }, MIC_DELAY_MS)
        return () => { live = false; clearTimeout(timer); listener.abort() }
      }
      case 'understand':
        calls.understand({ meeting_id: meetingId, member_id: null, expect: effect.expect,
          alternatives: effect.alternatives, source: 'browser' })
          .then((out) => send({ type: 'UNDERSTOOD', seq, out }))
          .catch((err) => send(failure(seq, err)))
        break
      case 'approve_section':
        calls.approveSection(meetingId, effect.key)
          .then(() => send({ type: 'DONE_SECTION', seq }))
          .catch((err) => send(failure(seq, err)))
        break
      case 'correct':
        effect.itemIds.reduce<Promise<unknown>>((p, id) => p.then(() => calls.correctItem(meetingId, id, effect.action, effect.text)), Promise.resolve())
          .then(() => send({ type: 'CORRECTED', seq }))
          .catch((err) => send(failure(seq, err)))
        break
      case 'reload':
        calls.readback(meetingId)
          .then((script) => send({ type: 'RELOADED', seq, script }))
          .catch((err) => send(failure(seq, err)))
        break
      case 'approve_all':
        calls.approveNotes(meetingId)
          .then((out) => send({ type: 'APPROVED_ALL', seq, line: out.line ?? { speak: '', show: 'Saved' } }))
          .catch((err) => send(failure(seq, err)))
        break
    }
    return () => { live = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [state.seq])

  return { state, dispatch, interim }
}
