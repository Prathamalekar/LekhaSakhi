// Ask Sakhi (section 8.4): answers questions, and only drafts proposals. Online only.
import { call } from '../api/client'
import type { ActionAnswer, AskOut, Id } from '../api/types'

export async function ask(body: { question: string; alternatives?: string[]; meeting_id?: Id | null; context_member_id?: Id | null }): Promise<AskOut> {
  return await call('post', '/assistant/ask', { body }) as AskOut
}

/** Her "haan" or "nahi" to the drafted action. "haan" sends it to the office bearers. */
export function answerAction(id: Id, body: { text?: string; alternatives?: string[]; decision?: 'yes' | 'no' }): Promise<ActionAnswer> {
  return call('post', '/assistant/actions/{action_id}/answer', { path: { action_id: id }, body })
}
