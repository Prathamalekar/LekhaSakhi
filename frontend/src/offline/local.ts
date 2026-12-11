// What the phone can say before the server has answered (section 7.2): the cash a meeting should
// hold, and a member's position at the last sync plus this phone's own entries since.
import type { Phone } from './log'
import type { Json, StoredEvent } from './types'

/** Group money that comes in as cash and posts on "haan" (meetings.group_transactions). */
const MONEY_IN = new Set(['grant', 'other_receipt'])

/** A spoken or tapped yes. The local parser (voice/parse, A3) replaces this list. */
const YES = new Set(['haan', 'han', 'ha', 'ji', 'ji haan', 'yes', 'sahi', 'हाँ', 'हां', 'हा', 'जी', 'जी हाँ', 'सही'])
const END_MARKS = '।.!,'

function withoutEndMarks(text: string): string {
  let end = text.length
  while (end > 0 && END_MARKS.includes(text[end - 1])) end--
  return text.slice(0, end)
}

export function isYes(said: unknown): boolean {
  return typeof said === 'string' && YES.has(withoutEndMarks(said.trim().toLowerCase()))
}

const num = (v: unknown) => (typeof v === 'number' ? v : 0)
const live = (e: StoredEvent) => e.status !== 'refused'

export interface TurnTotal {
  turn_id: string
  member_id: string
  savings: number
  repayment: number
  fine: number
  confirmed: boolean
  confirmEvent: StoredEvent | null
}

/** Each turn of a meeting from the log: what was recorded, corrected before "haan", and confirmed. */
export function turnsOf(events: StoredEvent[]): TurnTotal[] {
  const turns = new Map<string, TurnTotal>()
  for (const e of events.filter(live)) {
    const b = e.body as Json
    const id = String(b.turn_id ?? '')
    if (e.type === 'turn.started') {
      turns.set(id, { turn_id: id, member_id: String(b.member_id), savings: 0, repayment: 0, fine: 0, confirmed: false, confirmEvent: null })
    }
    const t = turns.get(id)
    if (!t) continue
    if (e.type === 'turn.recorded' && !t.confirmed) {
      // A new try replaces an unfinished one, as the server's record_turn does. The server may move
      // a kisht above what she owes into her bachat; the total, and so the cash, stays the same.
      t.savings = num(b.savings); t.repayment = num(b.repayment); t.fine = num(b.fine)
    }
    if (e.type === 'turn.corrected' && !t.confirmed) {
      const field = b.field as 'savings' | 'repayment' | 'fine'
      if (field in t) t[field] = num(b.amount)
    }
    if (e.type === 'turn.confirmed') { t.confirmed = true; t.confirmEvent = e }
  }
  return [...turns.values()]
}

/** Group rows answered "haan" in a meeting, with their kind, amount, interest and mode. */
function answeredRows(events: StoredEvent[]): Json[] {
  const rows = new Map<string, Json>()
  const yes: Json[] = []
  for (const e of events.filter(live)) {
    const b = e.body as Json
    if (e.type === 'group_transaction.added') rows.set(String(b.row_id), b)
    if (e.type === 'group_transaction.answered' && isYes(b.said)) {
      const row = rows.get(String(b.row_id))
      if (row) yes.push(row)
    }
  }
  return yes
}

const inCash = (row: Json) => (row.mode ?? 'cash') === 'cash'

/**
 * Cash the meeting should hold, from this phone's own events: confirmed turns, and group money
 * that came in as cash after "haan". Money going out is a proposal and posts only once signed, so
 * it is not taken off here (see cashAwaitingApproval); like the server, less than nothing is nothing.
 */
export async function expectedCash(phone: Phone, meetingId: string): Promise<number> {
  const events = await phone.storage.events(meetingId)
  let cash = 0
  for (const t of turnsOf(events)) if (t.confirmed) cash += t.savings + t.repayment + t.fine
  for (const row of answeredRows(events)) {
    if (MONEY_IN.has(String(row.kind)) && inCash(row)) cash += num(row.amount) + num(row.interest)
  }
  return Math.max(cash, 0)
}

/**
 * How the cash box changes once the proposals said "haan" to here are signed and carried out: an
 * expense or a VO repayment in cash and a bank deposit take cash out, a bank withdrawal brings it
 * in. The phone cannot know offline when the rules are met, so the count screen shows both.
 */
export async function cashAwaitingApproval(phone: Phone, meetingId: string): Promise<number> {
  let change = 0
  for (const row of answeredRows(await phone.storage.events(meetingId))) {
    const kind = String(row.kind)
    if (kind === 'bank_deposit') change -= num(row.amount)
    else if (kind === 'bank_withdrawal') change += num(row.amount)
    else if (!MONEY_IN.has(kind) && inCash(row)) change -= num(row.amount)
  }
  return change
}

export interface CachedPosition {
  savings_total: number
  loan: number
  interest_due: number
  fines_due: number
  as_of: string            // when the server gave it (ISO)
}

export interface LocalPosition extends CachedPosition {
  provisional: boolean     // say "pichhle sync tak" ("as of last sync")
}

interface SnapshotParts {
  positions?: Array<{ member_id: string; savings_total: number; loan: number }>
  dues?: Array<{ member_id: string; interest: number; fines: number; arrears: number }>
}

/** The group phone's copy: the snapshot's position and dues for her (pull.ts keeps it, with its time). */
async function fromSnapshot(phone: Phone, memberId: string): Promise<CachedPosition | null> {
  const snap = await phone.storage.cache<SnapshotParts>('snapshot')
  const held = snap?.positions?.find((p) => p.member_id === memberId)
  if (!held) return null
  const dues = snap?.dues?.find((d) => d.member_id === memberId)
  return { savings_total: held.savings_total, loan: held.loan, interest_due: dues?.interest ?? 0,
    fines_due: (dues?.fines ?? 0) + (dues?.arrears ?? 0), as_of: (await phone.storage.sync()).snapshot_at ?? '' }
}

/**
 * Her position at the last sync, plus savings this phone has taken from her since and the server
 * has not yet answered. A kisht is not split here (that needs her schedule), so a position with
 * any local entry is provisional.
 */
export async function localPosition(phone: Phone, memberId: string): Promise<LocalPosition | null> {
  const base = await phone.storage.cache<CachedPosition>(`position:${memberId}`) ?? await fromSnapshot(phone, memberId)
  const local = turnsOf(await phone.storage.events()).filter((t) =>
    t.member_id === memberId && t.confirmed && t.confirmEvent
    && (t.confirmEvent.status === 'waiting' || (t.confirmEvent.answered_at ?? '') > (base?.as_of ?? '')))
  if (!base && !local.length) return null
  const start: CachedPosition = base ?? { savings_total: 0, loan: 0, interest_due: 0, fines_due: 0, as_of: '' }
  const savings = local.reduce((n, t) => n + t.savings, 0)
  return { ...start, savings_total: start.savings_total + savings, provisional: local.length > 0 || !base }
}
