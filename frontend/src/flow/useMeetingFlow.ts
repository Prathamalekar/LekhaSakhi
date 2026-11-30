// Connects the turn machine to the listener, the speaker and the API. Enforces listen-or-speak:
// the mic is aborted before every sentence, and opens only MIC_DELAY_MS after speech has ended.
import { useEffect, useReducer, useRef, useState } from 'react'
import { api, ApiError } from '../api/client'
import type { Member, Phrases } from '../api/types'
import { chime } from '../voice/chime'
import type { Listener, Speaker } from '../voice/types'
import { initialTurn, reduce, type TurnEvent } from './machine'
import { MIC_DELAY_MS, type Outcome } from './states'

interface Options {
  meetingId: number
  member: Member
  phrases: Phrases
  listener: Listener | null   // null: no usable mic, the turn runs on taps and the keypad
  speaker: Speaker
  onFinish: (outcome: Outcome) => void
}

function apiFailure(seq: number, err: unknown): TurnEvent {
  if (err instanceof ApiError) return { type: 'API_ERROR', seq, message: err.show, line: err.line() }
  return { type: 'API_ERROR', seq, message: 'Kuch gadbad hui. Dobara koshish kijiye.', line: null }
}

export function useTurn({ meetingId, member, phrases, listener, speaker, onFinish }: Options) {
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
      case 'understand':
        api.understand({ meeting_id: meetingId, member_id: member.id, expect: effect.expect,
          alternatives: effect.alternatives, source: effect.source })
          .then((out) => send({ type: 'UNDERSTOOD', seq, out }))
          .catch((err) => send(apiFailure(seq, err)))
        break
      case 'create':
        api.createTransaction({ meeting_id: meetingId, member_id: member.id, source: effect.source,
          transcript: effect.transcript || undefined, alternatives: effect.alternatives, ...effect.amounts })
          .then((tx) => send({ type: 'TX_READY', seq, tx }))
          .catch((err) => send(apiFailure(seq, err)))
        break
      case 'correct':
        api.correct(effect.id, effect.field, effect.amount)
          .then((tx) => send({ type: 'TX_READY', seq, tx }))
          .catch((err) => send(apiFailure(seq, err)))
        break
      case 'confirm':
        api.confirm(effect.id)
          .then((out) => send({ type: 'CONFIRMED', seq, line: out.line }))
          .catch((err) => send(apiFailure(seq, err)))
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
