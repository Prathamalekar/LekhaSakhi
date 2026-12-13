// Connects the turn machine to the listener, the speaker and the store. Enforces listen-or-speak:
// the mic is aborted before every sentence, and opens only MIC_DELAY_MS after speech has ended.
// The store's functions come in as `calls` (store/meeting), so flow/ itself does no I/O.
import { useEffect, useReducer, useRef, useState } from 'react'
import type { Alternative, Amounts, Confirmed, CorrectTurnOut, Expect, Field, Id, Member, Phrases, Source, Transaction, Turn, Understood } from '../store/types'
import { ApiError } from '../store/types'
import { chime } from '../voice/chime'
import type { Listener, Speaker } from '../voice/types'
import { initialTurn, reduce, type TurnEvent } from './machine'
import { MIC_DELAY_MS, type Outcome } from './states'

/** The store calls a turn makes (store/meeting gives all of them). */
export interface TurnCalls {
  startTurn(meetingId: Id, memberId: Id): Promise<Turn>
  understand(body: { meeting_id: Id; member_id?: Id | null; expect: Expect; alternatives: Alternative[]; source: Source }): Promise<Understood>
  recordTurn(turnId: Id, amounts: Amounts, heard: { transcript?: string; alternatives?: Alternative[]; source: Source }): Promise<Transaction>
  confirmTurn(turnId: Id, said?: string): Promise<Confirmed>
  correctTurn(turnId: Id, field: Field, amount: number): Promise<CorrectTurnOut>
}

interface Options {
  meetingId: Id
  member: Member
  phrases: Phrases
  listener: Listener | null   // null: no usable mic, the turn runs on taps and the keypad
  speaker: Speaker
  calls: TurnCalls
  onFinish: (outcome: Outcome) => void
}

function apiFailure(seq: number, err: unknown): TurnEvent {
  if (err instanceof ApiError) return { type: 'API_ERROR', seq, message: err.show, line: err.line() }
  console.error('turn step failed', err)        // not the server's answer: a fault on this phone
  return { type: 'API_ERROR', seq, message: 'Kuch gadbad hui. Dobara koshish kijiye.', line: null }
}

export function useTurn({ meetingId, member, phrases, listener, speaker, calls, onFinish }: Options) {
  const [state, dispatch] = useReducer(reduce, undefined, initialTurn)
  const [interim, setInterim] = useState('')
  const finished = useRef(onFinish)
  finished.current = onFinish

  useEffect(() => {
    dispatch({ type: 'START', name: [member.name_devanagari, member.name_roman], phrases })
  }, [member, phrases])

  // Run the current effect exactly once per seq.
  useEffect(() => {
    const { effect, seq } = state
    let live = true
    const send = (e: TurnEvent) => { if (live) dispatch(e) }
    const failed = (err: unknown) => send(apiFailure(seq, err))

    switch (effect.kind) {
      case 'speak': {
        listener?.abort()                      // never listen while speaking
        if (effect.chime) chime(effect.chime)
        void speaker.speak(effect.line).then(() => send({ type: 'SPOKEN', seq }))
        return () => { live = false; speaker.cancel() }
      }
      case 'listen': {
        if (!listener) {
          send({ type: 'LISTEN_FAILED', seq, error: 'no-mic' })
          return () => { live = false }
        }
        setInterim('')
        const timer = setTimeout(() => {
          void listener.listen({ timeoutMs: effect.timeoutMs, onInterim: (t) => live && setInterim(t) })
            .then((heard) => {
              if (heard.kind === 'heard') send({ type: 'HEARD', seq, alternatives: heard.alternatives, source: 'browser' })
              else if (heard.kind === 'silence') send({ type: 'SILENCE', seq })
              else send({ type: 'LISTEN_FAILED', seq, error: heard.error })
            })
        }, MIC_DELAY_MS)
        return () => { live = false; clearTimeout(timer); listener.abort() }
      }
      case 'begin':
        calls.startTurn(meetingId, member.id)
          .then((turn) => send({ type: 'TURN_READY', seq, turn }))
          .catch(failed)
        break
      case 'understand':
        calls.understand({ meeting_id: meetingId, member_id: member.id, expect: effect.expect,
          alternatives: effect.alternatives, source: effect.source })
          .then((out) => send({ type: 'UNDERSTOOD', seq, out }))
          .catch(failed)
        break
      case 'record':
        calls.recordTurn(effect.turnId, effect.amounts, { transcript: effect.transcript || undefined,
          alternatives: effect.alternatives, source: effect.source })
          .then((tx) => send({ type: 'TX_READY', seq, tx }))
          .catch(failed)
        break
      case 'correct':
        calls.correctTurn(effect.turnId, effect.field, effect.amount)
          .then((out) => {
            if (out.pending) send({ type: 'TX_READY', seq, tx: out.pending })
            else send({ type: 'API_ERROR', seq, message: 'Sudhaar ka prastaav bana: do padadhikari manzoor karenge.', line: null })
          })
          .catch(failed)
        break
      case 'confirm':
        calls.confirmTurn(effect.turnId, effect.said || undefined)
          .then((out) => send({ type: 'CONFIRMED', seq, line: out.line }))
          .catch(failed)
        break
      case 'finish':
        listener?.abort()
        if (effect.outcome === 'recheck') chime('error')
        finished.current(effect.outcome)
        break
    }
    return () => { live = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [state.seq])

  return { state, dispatch, interim }
}
