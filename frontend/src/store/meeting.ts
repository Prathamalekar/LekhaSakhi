// Section 8.2: the meeting, on the group phone (and, in the browser, the bookkeeper's laptop).
// These are the online calls. A2 adds the offline twin of each (an event in the phone's log)
// behind the same functions, so the screens do not change.
import { call, download } from '../api/client'
import type {
  Agenda, Alternative, Amounts, CashCount, CloseOut, Confirmed, CorrectTurnOut, Expect, Field, Group,
  GroupTransaction, GroupTransactionIn, Id, Mark, Meeting, MeetingListItem, NoteCounts, NotesOut, Planned,
  Proposal, Readback, Source, Summary, Totals, Transaction, Turn, Understood, Utterance, UtteranceKind,
} from '../api/types'

// ---- The group and the meeting list
export function group(): Promise<Group> {
  return call('get', '/group')
}

export function meetings(): Promise<MeetingListItem[]> {
  return call('get', '/meetings')
}

/** The calendar from the bylaws, from `start` to `end` (YYYY-MM-DD). */
export function plan(start: string, end: string): Promise<Planned[]> {
  return call('get', '/meetings/plan', { query: { start, end } })
}

export function meeting(id: Id): Promise<Meeting> {
  return call('get', '/meetings/{meeting_id}', { path: { meeting_id: id } })
}

/** Start today's meeting, or resume the open one. It opens when three office bearers sign. */
export function startMeeting(opts: { date?: string; startNew?: boolean } = {}): Promise<Meeting> {
  return call('post', '/meetings', { body: { date: opts.date ?? null, start_new: opts.startNew ?? false } })
}

/** Only two office bearers came: it opens with the spoken reason, marked unverified. */
export function openWithTwo(meetingId: Id, reason: string): Promise<Meeting> {
  return call('post', '/meetings/{meeting_id}/open-with-reason', { path: { meeting_id: meetingId }, body: { reason } })
}

// ---- Attendance and the agenda
export function markAttendance(meetingId: Id, marks: Mark[]): Promise<unknown> {
  return call('post', '/meetings/{meeting_id}/attendance/marks', { path: { meeting_id: meetingId }, body: { marks } })
}

/** The present members ticked on the screen; every other member is marked absent. */
export function markPresent(meetingId: Id, memberIds: Id[], presentIds: Id[]): Promise<unknown> {
  const present = new Set(presentIds)
  return markAttendance(meetingId, memberIds.map((id) => ({ member_id: id, present: present.has(id) })))
}

export function agenda(meetingId: Id): Promise<Agenda> {
  return call('get', '/meetings/{meeting_id}/agenda', { path: { meeting_id: meetingId } })
}

// ---- A member's turn (section 12.3)
/** Her turn opens with what she owes today (`dues.line`, spoken to her only). */
export function startTurn(meetingId: Id, memberId: Id, paidBy?: Id): Promise<Turn> {
  return call('post', '/meetings/{meeting_id}/turns', {
    path: { meeting_id: meetingId }, body: { member_id: memberId, paid_by_member_id: paidBy ?? null },
  })
}

export interface Heard {
  transcript?: string
  alternatives?: Alternative[]
  confidence?: number | null
  source: Source
}

/** The amounts understood, saved as pending, with the read-back to speak. */
export function recordTurn(turnId: Id, amounts: Amounts, heard: Heard): Promise<Transaction> {
  return call('post', '/turns/{turn_id}/record', {
    path: { turn_id: turnId },
    body: {
      savings: amounts.savings ?? 0, repayment: amounts.repayment ?? 0, fine: amounts.fine ?? 0,
      transcript: heard.transcript || null, alternatives: heard.alternatives ?? [],
      confidence: heard.confidence ?? null, source: heard.source,
    },
  })
}

/** Her "haan": the pending amounts post to the books. */
export function confirmTurn(turnId: Id, said?: string): Promise<Confirmed> {
  return call('post', '/turns/{turn_id}/confirm', { path: { turn_id: turnId }, body: { said: said?.trim() || null } })
}

/** Before "haan" one amount is replaced (read it back again); after it, a correction proposal. */
export function correctTurn(turnId: Id, field: Field, amount: number, reason = ''): Promise<CorrectTurnOut> {
  return call('post', '/turns/{turn_id}/correct', { path: { turn_id: turnId }, body: { field, amount, reason } })
}

/** What was said, understood on the server: amounts, yes or no, a field, a number. */
export function understand(body: {
  meeting_id: Id
  member_id?: Id | null
  expect: Expect
  alternatives: Alternative[]
  source: Source
}): Promise<Understood> {
  return call('post', '/understand', { body: { ...body, member_id: body.member_id ?? null } })
}

// ---- Group money, withdrawals
/** Money in posts after "haan"; money out becomes a group_payment proposal. */
export async function addGroupMoney(meetingId: Id, body: GroupTransactionIn, said: string): Promise<GroupTransaction> {
  const row = await call('post', '/meetings/{meeting_id}/group-transactions', { path: { meeting_id: meetingId }, body })
  return call('post', '/group-transactions/{row_id}/confirm', { path: { row_id: row.id }, body: { said } })
}

export function requestWithdrawal(meetingId: Id, memberId: Id, amount: number, savingsType?: string): Promise<Proposal> {
  return call('post', '/meetings/{meeting_id}/withdrawals', {
    path: { meeting_id: meetingId },
    body: { member_id: memberId, amount, ...(savingsType ? { savings_type: savingsType } : {}) },
  })
}

// ---- Count, close, seal
/** The treasurer's count: a total, the note counter's notes, or both; and why it differs. */
export function countCash(meetingId: Id, body: { counted?: number; notes?: NoteCounts; reason?: string }): Promise<CashCount> {
  return call('post', '/meetings/{meeting_id}/cash-count', { path: { meeting_id: meetingId }, body })
}

export function summary(meetingId: Id): Promise<Summary> {
  return call('get', '/meetings/{meeting_id}/summary', { path: { meeting_id: meetingId } })
}

export function totals(meetingId: Id): Promise<Totals> {
  return call('get', '/meetings/{meeting_id}/totals', { path: { meeting_id: meetingId } })
}

export function close(meetingId: Id): Promise<CloseOut> {
  return call('post', '/meetings/{meeting_id}/close', { path: { meeting_id: meetingId } })
}

/** The seal is a proposal: three office bearers sign it. */
export function requestSeal(meetingId: Id): Promise<Proposal> {
  return call('post', '/meetings/{meeting_id}/seal', { path: { meeting_id: meetingId } })
}

export function exportCsv(meetingId: Id): Promise<Blob> {
  return download('/meetings/{meeting_id}/export.csv', { path: { meeting_id: meetingId } })
}

// ---- Notes (docs/NOTES_ARCHITECTURE.md): text only, never audio.
// The notes themselves are JSON the contract does not describe, so NotesOut is typed by hand.
export function addUtterance(meetingId: Id, body: {
  kind: UtteranceKind
  text: string
  member_id?: Id | null
  alternatives?: Alternative[]
  confidence?: number | null
  source?: Source
}): Promise<Utterance> {
  return call('post', '/meetings/{meeting_id}/utterances', { path: { meeting_id: meetingId }, body })
}

export async function draftNotes(meetingId: Id, force = false): Promise<NotesOut> {
  return await call('post', '/meetings/{meeting_id}/notes/draft', { path: { meeting_id: meetingId }, body: { force } }) as unknown as NotesOut
}

export async function notes(meetingId: Id): Promise<NotesOut> {
  return await call('get', '/meetings/{meeting_id}/notes', { path: { meeting_id: meetingId } }) as unknown as NotesOut
}

export function readback(meetingId: Id): Promise<Readback> {
  return call('get', '/meetings/{meeting_id}/notes/readback', { path: { meeting_id: meetingId } })
}

export async function approveSection(meetingId: Id, key: string): Promise<NotesOut> {
  return await call('post', '/meetings/{meeting_id}/notes/sections/{key}/approve', { path: { meeting_id: meetingId, key } }) as unknown as NotesOut
}

export function correctItem(meetingId: Id, itemId: string, action: 'remove' | 'replace', text = ''): Promise<{ section_key: string }> {
  return call('post', '/meetings/{meeting_id}/notes/items/{item_id}/correct', {
    path: { meeting_id: meetingId, item_id: itemId }, body: { action, text_hi: text },
  })
}

export async function approveNotes(meetingId: Id): Promise<NotesOut> {
  return await call('post', '/meetings/{meeting_id}/notes/approve', { path: { meeting_id: meetingId } }) as unknown as NotesOut
}

export function exportNotes(meetingId: Id, format: 'md' | 'json'): Promise<Blob> {
  return download('/meetings/{meeting_id}/notes/export', { path: { meeting_id: meetingId }, query: { format } })
}
