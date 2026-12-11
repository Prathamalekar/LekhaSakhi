// Ask Sakhi (the button on every screen). Online the server's Gemini runs the app's own tools for her
// (assistant/sakhi.py) and may open a screen or draft something for her "haan". With no internet, or
// no Gemini on the server, the phone decides by itself: its keyword rules, then its own small model.
import { call } from '../api/client'
import { ApiError } from '../api/errors'
import type { Place } from '../flow/route'
import type { Id, Line } from '../api/types'
import { say } from '../voice/readback'
import { modelIfLoaded } from './intentModel'
import { decide, type Decision } from './route'

export type PendingKind = 'goal' | 'income' | 'loan_request' | 'fund_action'

export interface SakhiReply {
  answer: Line
  via: 'gemini' | 'fallback' | 'not_set' | 'busy'
  model: string | null
  open: { place: Place; amount: number | null } | null
  pending: { kind: PendingKind; id: Id; line: Line } | null
  tools: string[]
}

export type Outcome =
  | { kind: 'reply'; reply: SakhiReply }
  | { kind: 'offline'; decision: Decision; why: 'no_internet' | 'not_set' | 'busy' }

export interface SakhiDeps {
  server: (question: string, places: Place[], memberId: Id | null, meetingId: Id | null) => Promise<SakhiReply>
  offline: (text: string, places: Place[]) => Promise<Decision>
  online: () => boolean
}

async function askServer(question: string, places: Place[], memberId: Id | null, meetingId: Id | null): Promise<SakhiReply> {
  const out = await call('post', '/sakhi/ask', { body: { question, places, member_id: memberId, meeting_id: meetingId } })
  return out as SakhiReply
}

// Offline the server is not asked again: only the phone's own rules and model.
const real: SakhiDeps = {
  server: askServer,
  offline: (text, places) => decide(text, places, { server: async () => null, model: modelIfLoaded, online: () => false }),
  online: () => typeof navigator === 'undefined' || navigator.onLine !== false,
}

export async function ask(question: string, places: Place[], memberId: Id | null, meetingId: Id | null = null,
  deps: SakhiDeps = real): Promise<Outcome> {
  const text = question.trim()
  if (deps.online()) {
    try {
      const reply = await deps.server(text, places, memberId, meetingId)
      if (reply.via !== 'not_set' && reply.via !== 'busy') return { kind: 'reply', reply }
      return { kind: 'offline', decision: await deps.offline(text, places), why: reply.via }
    } catch (err) {
      if (!(err instanceof ApiError)) throw err
      // A server without Sakhi yet (404, or 405 where its pages answer every path) or failing (5xx) is as good as none: the phone answers.
      if (err.status === 404 || err.status === 405 || err.status >= 500) return { kind: 'offline', decision: await deps.offline(text, places), why: 'busy' }
      if (err.status !== 0) throw err
    }
  }
  return { kind: 'offline', decision: await deps.offline(text, places), why: 'no_internet' }
}

export interface PendingAnswer { result: string; line: Line }

/** Her "haan" or "nahi" to a draft, sent to the route of its kind. Nothing counts before "haan". */
export async function answerPending(kind: PendingKind, id: Id,
  said: { text?: string; alternatives?: string[]; decision?: 'yes' | 'no' }): Promise<PendingAnswer> {
  switch (kind) {
    case 'goal': {
      const r = await call('post', '/planner/goals/{goal_id}/answer', { path: { goal_id: id }, body: said })
      return { result: r.result, line: r.line }
    }
    case 'income': {
      const r = await call('post', '/livelihoods/entries/{entry_id}/answer', { path: { entry_id: id }, body: said })
      return { result: r.result, line: r.line }
    }
    case 'fund_action': {
      const r = await call('post', '/assistant/actions/{action_id}/answer', { path: { action_id: id }, body: said })
      return { result: r.result, line: r.answer }
    }
    case 'loan_request': {
      const words = said.decision === 'yes' ? 'haan' : said.decision === 'no' ? 'nahi' : said.text ?? ''
      const r = await call('post', '/loans/requests/{request_id}/answer', { path: { request_id: id }, body: { said: words } })
      const result = r.status === 'requested' ? 'kept' : r.status === 'cancelled' ? 'dropped' : 'unclear'
      return { result, line: say(result === 'kept' ? 'me_loan_ask_sent' : result === 'dropped' ? 'me_loan_ask_dropped' : 'me_loan_ask_haan') }
    }
  }
}
