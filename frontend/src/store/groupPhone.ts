// The meeting on a bound group phone (docs/ANDROID_APP.md section 3.2, option 2): every write is
// an event in the phone's own log first, then the outbox sends it. When the server is reachable
// the screen waits for its verdict, so a refusal is said at once (with its spoken reason);
// offline, the phone answers from the log and the last snapshot. Either way the answer has the
// shape of the online route's, so the screens and the turn machine cannot tell which answered.
//
// The browser has no group phone (useGroupPhone(null)): store/meeting then calls the server.
import { serverUnreachable } from '../api/client'
import { ApiError } from '../api/errors'
import type {
  Alternative, Amounts, CashCount, Confirmed, CorrectTurnOut, Expect, Field, Group, Id, Mark, Meeting, MeetingListItem, Member,
  Proposal, Source, Summary, Transaction, Turn, Understood, Utterance, UtteranceKind,
} from '../api/types'
import type { components } from '../api/schema'
import { expectedCash, turnsOf } from '../offline/local'
import { appendEvent, type Phone } from '../offline/log'
import { indiaToday, newId } from '../offline/ids'
import { flushOutbox } from '../offline/outbox'
import type { EventType, Json, StoredEvent } from '../offline/types'
import { yesNo } from '../voice/parse/intents'
import { NameIndex, personOf } from '../voice/parse/names'
import { duesLine, readBack, say, type Line, type Name } from '../voice/readback'
import { normalisePayment, understandLocal, unusualReasons } from '../voice/understand'

type Snapshot = components['schemas']['SnapshotOut']
type Directory = components['schemas']['DirectoryOut']

let phone: Phone | null = null

/** The native layer hands the bound group phone over at start (A4); null in the browser. */
export function useGroupPhone(next: Phone | null): void {
  phone = next
}

export const groupPhone = (): Phone | null => phone

/** The outbox's last try, or any request a moment ago, found no server: no need to ask now. */
export async function knownOffline(p: Phone, now = Date.now()): Promise<boolean> {
  if (serverUnreachable(now)) return true
  const box = await p.storage.outbox()
  return Boolean(box && box.backoff_ms > 0 && now < box.next_try_at)
}

// ---- What the phone knows ------------------------------------------------------------------------

async function snapshot(p: Phone): Promise<Snapshot> {
  const snap = await p.storage.cache<Snapshot>('snapshot')
  if (!snap) throw new ApiError(0, 'no_snapshot', 'no snapshot', null, 'Pehle ek baar internet se jodiye.')
  return snap
}

const nameOf = (m: { name_roman: string; name_devanagari?: string | null }): Name => {
  const p = personOf({ id: '', ...m })
  return [p.name_devanagari, p.name_roman]
}

async function memberOf(p: Phone, memberId: Id): Promise<Snapshot['members'][number]> {
  const m = (await snapshot(p)).members.find((x) => x.id === memberId)
  if (!m) throw new ApiError(422, 'unknown_member', 'unknown member', null, 'Yeh sadasya is samooh mein nahi hain.')
  return m
}

async function directory(p: Phone): Promise<NameIndex> {
  const snap = await snapshot(p)
  const dir = await p.storage.cache<Directory>('directory')
  const variants = new Map((dir?.members ?? []).map((m) => [m.member_id, m.variants ?? []]))
  return new NameIndex(snap.members.filter((m) => m.status === 'active').map((m) => personOf(m, variants.get(m.id) ?? [])))
}

async function meetingEvents(p: Phone, meetingId: Id): Promise<StoredEvent[]> {
  return (await p.storage.events(meetingId)).filter((e) => e.status !== 'refused')
}

/** Her turn still open on this phone, as the server's start_turn resumes it: the phone's last turn
 *  started (one open turn per device), hers in this meeting with the same payer, not yet confirmed. */
async function openTurnFor(p: Phone, meetingId: Id, memberId: Id, paidBy?: Id): Promise<Id | null> {
  const live = (await p.storage.events()).filter((e) => e.status !== 'refused')
  const last = live.filter((e) => e.type === 'turn.started').at(-1)
  if (!last || last.meeting_id !== meetingId) return null
  const b = last.body as Json
  if (String(b.member_id) !== memberId || (b.paid_by_member_id ?? null) !== (paidBy ?? null)) return null
  const id = String(b.turn_id)
  return turnsOf(live.filter((e) => e.meeting_id === meetingId)).find((t) => t.turn_id === id)?.confirmed ? null : id
}

/** Her turn's member, from its turn.started event. */
async function turnStart(p: Phone, turnId: Id): Promise<StoredEvent> {
  const started = (await p.storage.events()).find((e) => e.type === 'turn.started' && (e.body as Json).turn_id === turnId)
  if (!started) throw new ApiError(404, 'unknown_turn', 'unknown turn', null, 'Yeh baari is phone par nahi mili.')
  return started
}

/** Her loan and the interest due today, for the kisht rules; and the group's savings amount. */
async function rulesFor(p: Phone, memberId: Id) {
  const snap = await snapshot(p)
  const dues = snap.dues.find((d) => d.member_id === memberId)
  const held = snap.positions.find((x) => x.member_id === memberId)
  return {
    balance: { loan_principal: held?.loan ?? 0, interest_now: dues?.interest ?? 0 },
    rules: { savings_per_meeting: Number(snap.bylaws.rules.compulsory_savings ?? 0) },
  }
}

// ---- Writing: the log first, then the server's verdict if it can be had ----------------------------

/** Append, then try to send. A refusal is thrown as the server said it; offline, the event waits. */
async function write(p: Phone, type: EventType, body: Json, meetingId: Id | null): Promise<StoredEvent> {
  const event = await appendEvent(p, type, body, { meetingId })
  await flushOutbox(p).catch(() => null)                // no network: it stays waiting
  const now = (await p.storage.events()).find((e) => e.id === event.id) ?? event
  if (now.status === 'refused') {
    throw new ApiError(409, now.error_code ?? 'refused', `refused: ${now.error_code}`, now.speak, now.show ?? 'Yeh nahi ho saka.')
  }
  return now
}

const milli = (c: number | null | undefined) => (c == null ? null : Math.round(c * 1000))
const alternativesOf = (alts: Alternative[] = []) => alts.slice(0, 10).map((a) => ({ text: a.text.slice(0, 500), confidence: milli(a.confidence) ?? 0 }))

// ---- The meeting -------------------------------------------------------------------------------------

/** The meeting as the phone knows it: its own events over the last snapshot. */
export async function localMeeting(p: Phone, meetingId: Id): Promise<Meeting> {
  const snap = await snapshot(p)
  const events = await meetingEvents(p, meetingId)
  const started = events.find((e) => e.type === 'meeting.started')
  const known = snap.meeting?.id === meetingId ? snap.meeting : null
  // Once the server has answered the start, its answer stands: the meeting's number and its real
  // opening proposal. Until then the start event's id stands for the proposal (S3 signs that event).
  const answered = started && started.status !== 'waiting' ? (started.result as Json | null) : null
  if (!started && !known) throw new ApiError(404, 'unknown_meeting', 'unknown meeting', null, 'Yeh baithak is phone par nahi hai.')
  const approvals = new Set(events.filter((e) => e.type === 'signature.offline' && started
    && (e.body as Json).subject_event_id === started.id && (e.body as Json).decision === 'approve').map((e) => String((e.body as Json).person_id)))
  const withReason = events.find((e) => e.type === 'meeting.opened_with_reason')
  const counted = [...events].reverse().find((e) => e.type === 'cash.counted')
  const sealAsked = [...events].reverse().find((e) => e.type === 'meeting.seal_requested')
  let status = known?.status ?? String(answered?.status ?? 'opening')
  if (status === 'opening' && (approvals.size >= 3 || withReason)) status = 'open'
  if (events.some((e) => e.type === 'meeting.closed') || (counted && closesWith(counted))) status = 'closed'
  const present = new Set<string>()
  for (const e of events.filter((x) => x.type === 'attendance.marked')) {
    for (const m of ((e.body as Json).marks as Array<{ member_id: string; present: boolean }>)) {
      if (m.present) present.add(m.member_id); else present.delete(m.member_id)
    }
  }
  return {
    id: meetingId, number: known?.number ?? Number(answered?.number ?? 0), type: 'regular',
    date: String(known?.date ?? (started?.body as Json | undefined)?.date ?? snap.dues_date), status,
    verified: !withReason, expected_cash: null,
    counted_cash: counted ? Number((counted.body as Json).counted ?? 0) : null,
    opening_proposal_id: answered?.opening_proposal_id ? String(answered.opening_proposal_id) : started?.id ?? null, opening_reason: withReason ? String((withReason.body as Json).reason) : '',
    present_member_ids: [...present], resumed: Boolean(known), seal_proposal_id: sealAsked?.id ?? null,
    waiting_proposals: 0, cash_reason: counted ? String((counted.body as Json).reason ?? '') : '',
    closing_cash: null, closing_bank: null,
  }
}

/** The server closes the money part when the count matches or a reason is given (and nothing waits). */
const closesWith = (counted: StoredEvent) => Boolean((counted.result as Json | null)?.closed)

export async function startMeeting(p: Phone, opts: { date?: string; startNew?: boolean }): Promise<Meeting> {
  const snap = await snapshot(p)
  const open = snap.meeting
  if (open && !opts.startNew && open.status !== 'closed' && open.status !== 'sealed') return localMeeting(p, open.id)
  // A start the server refused is no meeting: the next start makes a new one.
  const mine = (await p.storage.events()).filter((e) => e.type === 'meeting.started' && e.status !== 'refused').at(-1)
  if (mine && !opts.startNew) {
    const m = await localMeeting(p, mine.meeting_id!)
    if (m.status !== 'closed' && m.status !== 'sealed') return { ...m, resumed: true }
  }
  const meetingId = newId()
  // No date: today, as the online route does (the snapshot's dues_date is the next planned meeting).
  await write(p, 'meeting.started', { meeting_id: meetingId, date: opts.date ?? indiaToday() }, meetingId)
  return localMeeting(p, meetingId)
}

export async function openWithTwo(p: Phone, meetingId: Id, reason: string): Promise<Meeting> {
  await write(p, 'meeting.opened_with_reason', { reason: reason.slice(0, 500) }, meetingId)
  return localMeeting(p, meetingId)
}

export async function markAttendance(p: Phone, meetingId: Id, marks: Mark[]): Promise<{ marked: number }> {
  await write(p, 'attendance.marked', { marks: marks.map((m) => ({ member_id: m.member_id, present: m.present ?? true,
    late: m.late ?? false, reason: m.reason ?? '' })) }, meetingId)
  return { marked: marks.length }
}

// ---- Her turn ------------------------------------------------------------------------------------------

async function paidHere(p: Phone, meetingId: Id, memberId: Id) {
  const paid = { savings: 0, repayment: 0, fine: 0 }
  for (const t of turnsOf(await meetingEvents(p, meetingId))) {
    if (t.member_id === memberId && t.confirmed) { paid.savings += t.savings; paid.repayment += t.repayment; paid.fine += t.fine }
  }
  return paid
}

export async function startTurn(p: Phone, meetingId: Id, memberId: Id, paidBy?: Id): Promise<Turn> {
  const member = await memberOf(p, memberId)
  const snap = await snapshot(p)
  const d = snap.dues.find((x) => x.member_id === memberId)
  if (!d) throw new ApiError(409, 'member_not_active', 'member not active', null, 'Inki baari nahi hai.')
  const open = await openTurnFor(p, meetingId, memberId, paidBy)
  const turnId = open ?? newId()
  if (!open) await write(p, 'turn.started', { turn_id: turnId, member_id: memberId, paid_by_member_id: paidBy ?? null }, meetingId)
  const before = d.paid ?? {}
  const here = await paidHere(p, meetingId, memberId)
  const paid = { savings: (before.savings ?? 0) + here.savings, repayment: (before.repayment ?? 0) + here.repayment, fine: (before.fine ?? 0) + here.fine }
  const left = Math.max(d.total - paid.savings - paid.repayment - paid.fine, 0)
  return {
    id: turnId, meeting_id: meetingId, member_id: memberId, paid_by_member_id: paidBy ?? null, status: 'open', recheck: null,
    dues: { member_id: memberId, savings: d.savings, voluntary: d.voluntary, interest: d.interest, instalment: d.instalment,
      fines: d.fines, arrears: d.arrears, total: d.total, paid, left, line: duesLine(nameOf(member), d) },
  }
}

/** Her pending amounts read back, as payment_out says them (the kisht split preview needs the server). */
async function pendingOut(p: Phone, turnId: Id, moved: string[] = []): Promise<Transaction> {
  const started = await turnStart(p, turnId)
  const body = started.body as Json
  const memberId = String(body.member_id)
  const turn = turnsOf(await meetingEvents(p, started.meeting_id!)).find((t) => t.turn_id === turnId)
  if (!turn || turn.confirmed) throw new ApiError(409, 'nothing_pending', 'nothing pending', null, 'Is baari mein kuch baaki nahi.')
  const { balance, rules } = await rulesFor(p, memberId)
  const payment = { savings: turn.savings, repayment: turn.repayment, fine: turn.fine }
  let line: Line = readBack(nameOf(await memberOf(p, memberId)), payment.savings || null, payment.repayment || null, payment.fine || null)
  if (body.paid_by_member_id) {
    const payer = say('turn_paid_by', { name: nameOf(await memberOf(p, String(body.paid_by_member_id))) })
    line = { speak: `${payer.speak} ${line.speak}`, show: `${payer.show} ${line.show}` }
  }
  return {
    id: turnId, turn_id: turnId, meeting_id: started.meeting_id!, member_id: memberId, status: 'pending',
    savings: payment.savings, repayment: payment.repayment, fine: payment.fine,
    total: payment.savings + payment.repayment + payment.fine, entries: [], split: null,
    unusual: [...moved, ...unusualReasons(payment, balance, rules)], read_back: line, shortfall_line: null,
  }
}

export async function recordTurn(p: Phone, turnId: Id, amounts: Amounts,
  heard: { transcript?: string; alternatives?: Alternative[]; confidence?: number | null; source: Source }): Promise<Transaction> {
  const started = await turnStart(p, turnId)
  const { balance } = await rulesFor(p, String((started.body as Json).member_id))
  const said = { savings: amounts.savings ?? 0, repayment: amounts.repayment ?? 0, fine: amounts.fine ?? 0 }
  if (!said.savings && !said.repayment && !said.fine) throw new ApiError(422, 'nothing_to_save', 'nothing to save', null, 'Koi rakam nahi boli.')
  const [payment, moved] = normalisePayment(said, balance)   // as record_turn does: kisht above the loan is bachat
  await write(p, 'turn.recorded', {
    turn_id: turnId, savings: payment.savings, repayment: payment.repayment, fine: payment.fine,
    transcript: heard.transcript?.slice(0, 1000) || null, alternatives: alternativesOf(heard.alternatives),
    confidence: milli(heard.confidence), source: heard.source,
  }, started.meeting_id)
  return pendingOut(p, turnId, moved)
}

export async function confirmTurn(p: Phone, turnId: Id, said?: string): Promise<Confirmed> {
  const started = await turnStart(p, turnId)
  if (said) {                                          // as the server's _answer: it must be a "haan"
    const answer = yesNo(said)
    if (answer === 'no') throw new ApiError(409, 'said_no', 'said no', say('turn_said_no').speak, say('turn_said_no').show)
    if (answer !== 'yes') throw new ApiError(422, 'say_again', 'say again', say('turn_say_again').speak, say('turn_say_again').show)
  }
  await pendingOut(p, turnId)                          // something must be pending
  await write(p, 'turn.confirmed', { turn_id: turnId, said: said?.trim().slice(0, 200) || null }, started.meeting_id)
  const member = await memberOf(p, String((started.body as Json).member_id))
  return { member: { id: member.id, name_roman: member.name_roman, name_devanagari: member.name_devanagari ?? '',
    savings_total: 0, loan_principal: 0, interest_due: 0 } as Member, entries: [], line: say('saved') }
}

export async function correctTurn(p: Phone, turnId: Id, field: Field, amount: number, reason = ''): Promise<CorrectTurnOut> {
  const started = await turnStart(p, turnId)
  const turn = turnsOf(await meetingEvents(p, started.meeting_id!)).find((t) => t.turn_id === turnId)
  const event = await write(p, 'turn.corrected', { turn_id: turnId, field, amount, reason: reason.slice(0, 500) }, started.meeting_id)
  if (turn && !turn.confirmed) return { pending: await pendingOut(p, turnId), proposal: null }
  // After "haan" a correction is a proposal: the office bearers sign it.
  return { pending: null, proposal: { id: event.id, kind: 'correction', status: 'pending' } as Proposal }
}

/** What was said, understood on the phone: the same answer as POST /understand. */
export async function understand(p: Phone, body: { meeting_id: Id; member_id?: Id | null; expect: Expect;
  alternatives: Alternative[]; source: Source; waiting_for?: 'confirm' | 'turn' | null }): Promise<Understood> {
  const ctx = { directory: await directory(p), waitingFor: body.waiting_for ?? null,
    turn: undefined as undefined | { name: Name; balance: { loan_principal: number; interest_now: number }; rules: { savings_per_meeting: number } } }
  if (body.expect === 'amounts') {
    if (!body.member_id) throw new ApiError(422, 'member_required', 'member_id is needed to understand amounts.')
    ctx.turn = { name: nameOf(await memberOf(p, body.member_id)), ...(await rulesFor(p, body.member_id)) }
  }
  const out = understandLocal(body.expect as Parameters<typeof understandLocal>[0],
    body.alternatives.map((a) => ({ text: a.text, confidence: a.confidence ?? 0 })), ctx)
  return out as unknown as Understood
}

// ---- Group money, the count, the seal --------------------------------------------------------------

export async function addGroupMoney(p: Phone, meetingId: Id, body: Json, said: string): Promise<Json> {
  const rowId = newId()
  await write(p, 'group_transaction.added', { ...body, row_id: rowId }, meetingId)
  const answered = await write(p, 'group_transaction.answered', { row_id: rowId, said }, meetingId)
  return { id: rowId, meeting_id: meetingId, ...body, status: (answered.result as Json | null)?.status ?? 'waiting',
    entry_id: null, proposal_id: (answered.result as Json | null)?.proposal_id ?? null }
}

export async function countCash(p: Phone, meetingId: Id, body: { counted?: number; notes?: Record<string, number>; reason?: string }): Promise<CashCount> {
  const expected = await expectedCash(p, meetingId)
  const event = await write(p, 'cash.counted', { counted: body.counted ?? null, notes: body.notes ?? null, reason: (body.reason ?? '').slice(0, 500) }, meetingId)
  const r = event.result as Json | null
  const counted = Number(r?.counted ?? body.counted ?? 0)
  const exp = Number(r?.expected ?? expected)
  const difference = exp - counted
  const explained = Boolean(body.reason?.trim()) && difference !== 0
  const waiting = Number(r?.waiting_proposals ?? 0)
  let line = difference === 0 ? say('cash_matches')
    : explained ? say('cash_reason_noted', { difference: Math.abs(difference) })
      : say('cash_differs', { expected: exp, counted, difference: Math.abs(difference) })
  const closed = Boolean(r?.closed)
  if (waiting && !closed && (difference === 0 || explained)) line = say('meeting_proposals_waiting')
  return { matches: difference === 0, expected: exp, counted, difference, explained, closed, waiting_proposals: waiting,
    recheck_member_ids: [], line }
}

/** With no network, the meeting this phone knows is open (from the snapshot or its own start), so
 *  Home shows "continue" and not "start" while one is running. */
export async function localMeetings(p: Phone): Promise<MeetingListItem[]> {
  const snap = await snapshot(p)
  const mine = (await p.storage.events()).filter((e) => e.type === 'meeting.started' && e.status !== 'refused').at(-1)
  const id = mine?.meeting_id ?? snap.meeting?.id
  if (!id) return []
  const s = await summary(p, id).catch(() => null)
  if (!s || s.meeting.status === 'closed') return []
  const paid = s.members.filter((m) => m.status === 'confirmed')
  return [{
    id, number: s.meeting.number, date: s.meeting.date, status: s.meeting.status, verified: s.meeting.verified,
    expected_cash: s.meeting.expected_cash ?? null, counted_cash: s.meeting.counted_cash ?? null,
    confirmed_total: s.members.reduce((t, m) => t + m.savings + m.repayment + m.fine, 0), members_paid: paid.length,
  }]
}

export async function summary(p: Phone, meetingId: Id): Promise<Summary> {
  const snap = await snapshot(p)
  const meeting = await localMeeting(p, meetingId)
  const expected = await expectedCash(p, meetingId)
  const turns = turnsOf(await meetingEvents(p, meetingId))
  // As the server: a member is absent only once marked so.
  const marks = new Map<string, boolean>()
  for (const e of (await meetingEvents(p, meetingId)).filter((x) => x.type === 'attendance.marked')) {
    for (const m of (e.body as Json).marks as Array<{ member_id: string; present: boolean }>) marks.set(m.member_id, m.present)
  }
  const members = snap.members.filter((m) => m.status === 'active').map((m) => {
    const mine = turns.filter((t) => t.member_id === m.id)
    const done = mine.filter((t) => t.confirmed)
    const here = marks.get(m.id) ?? true
    const status = mine.some((t) => !t.confirmed && t.savings + t.repayment + t.fine > 0) ? 'pending'
      : done.length ? 'confirmed' : here ? 'waiting' : 'absent'
    return { member_id: m.id, name_roman: m.name_roman, present: here, status,
      savings: done.reduce((n, t) => n + t.savings, 0), repayment: done.reduce((n, t) => n + t.repayment, 0), fine: done.reduce((n, t) => n + t.fine, 0) }
  })
  return { meeting: { ...meeting, expected_cash: expected }, expected_cash: expected, members, line: say('close_meeting', { total: expected }) } as Summary
}

export async function closeMeeting(p: Phone, meetingId: Id): Promise<Json> {
  const event = await write(p, 'meeting.closed', {}, meetingId)
  return { meeting: await localMeeting(p, meetingId), ...((event.result as Json | null) ?? {}) }
}

export async function requestSeal(p: Phone, meetingId: Id): Promise<Proposal> {
  // As the server: the waiting seal request, if there is one (after the close nothing changes, and
  // the office bearers' QR answers are tied to it), else a new one.
  const waiting = (await meetingEvents(p, meetingId)).filter((e) => e.type === 'meeting.seal_requested').at(-1)
  const event = waiting ?? await write(p, 'meeting.seal_requested', {}, meetingId)
  const r = event.result as Json | null
  return { id: String(r?.proposal_id ?? event.id), kind: 'seal', status: String(r?.status ?? 'pending'), meeting_id: meetingId } as Proposal
}

export async function addUtterance(p: Phone, meetingId: Id, body: { kind: UtteranceKind; text: string; member_id?: Id | null;
  alternatives?: Alternative[]; confidence?: number | null; source?: Source }): Promise<Utterance> {
  const id = newId()
  const event = await write(p, 'utterance.recorded', { utterance_id: id, kind: body.kind ?? 'discussion', text: body.text.slice(0, 1000),
    member_id: body.member_id ?? null, alternatives: alternativesOf(body.alternatives), confidence: milli(body.confidence),
    source: body.source ?? 'keypad' }, meetingId)
  return { id, seq: Number((event.result as Json | null)?.seq ?? 0), kind: body.kind, member_id: body.member_id ?? null,
    text: body.text, confidence: body.confidence ?? null, spoken_at: event.at, source: body.source ?? 'keypad' } as Utterance
}

/** The group, as the snapshot left it: members with their positions (each said only to her). */
export async function group(p: Phone): Promise<Group> {
  const snap = await snapshot(p)
  const rules = snap.bylaws.rules as Record<string, unknown>
  return {
    id: snap.group.id, name: snap.group.name, savings_per_meeting: Number(rules.compulsory_savings ?? 0),
    interest_rate_percent_per_month: Number(rules.loan_interest_percent_per_month ?? 0),
    meeting_frequency: String(rules.meeting_frequency ?? 'monthly'),
    khata: { savings: 0, earnings: 0, loans_out: 0 } as Group['khata'],
    members: snap.members.filter((m) => m.status === 'active').map((m) => {
      const held = snap.positions.find((x) => x.member_id === m.id)
      const d = snap.dues.find((x) => x.member_id === m.id)
      return { id: m.id, name_roman: m.name_roman, name_devanagari: nameOf(m)[0], status: m.status,
        savings_total: held?.savings_total ?? 0, loan_principal: held?.loan ?? 0, interest_due: d?.interest ?? 0 }
    }),
  } as Group
}
