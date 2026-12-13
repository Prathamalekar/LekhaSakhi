// The meeting phone's events, carried by QR, as one CSV the admin keeps with no network: each turn
// (savings, repayment, fine, and whether she said "haan"), the group's money, bank rows, loan requests,
// the cash count, and what was said in the discussion. The amounts are the phone's, waiting for the
// server's check; the CSV says so in its "haan" column.

/** What the CSV reads of each carried event (the phone's signed envelope has more). */
export interface CarriedEvent { type: string; meeting_id: string | null; at: string; body: Record<string, unknown> }

type Names = Record<string, [string, string]>

const HEAD = ['date', 'meeting', 'type', 'member', 'savings', 'repayment', 'fine', 'amount', 'detail', 'haan']

interface Turn { at: string; meeting: string | null; member: string; paidBy: string | null; savings: number;
  repayment: number; fine: number; confirmed: boolean }
interface Row { at: string; meeting: string | null; kind: string; amount: number; detail: string; confirmed: boolean | null }

const num = (v: unknown): number => (typeof v === 'number' && Number.isFinite(v) ? v : 0)
const str = (v: unknown): string => (typeof v === 'string' ? v : '')
const yes = (said: unknown): boolean => /^\s*(haan|han|ha|yes|हाँ|हां|हा)\b/i.test(str(said)) || said === true

/** One cell: quoted, and a leading = + - @ made plain text so a spreadsheet never runs it. */
function cell(value: string | number): string {
  let text = String(value)
  if (/^[=+\-@\t\r]/.test(text)) text = `'${text}`
  return /[",\n\r]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text
}

interface Replayed { turns: Turn[]; rows: Row[]; extra: string[][] }

function replay(events: CarriedEvent[], names: Names): Replayed {
  const dates = new Map<string, string>()
  const turns = new Map<string, Turn>()
  const rows = new Map<string, Row>()
  const extra: string[][] = []
  const who = (id: unknown) => names[str(id)]?.[1] ?? str(id)
  const dayOf = (e: CarriedEvent) => (e.meeting_id && dates.get(e.meeting_id)) || e.at.slice(0, 10)

  for (const e of events) {
    const b = e.body
    switch (e.type) {
      case 'meeting.started':
        dates.set(str(b.meeting_id), str(b.date))
        break
      case 'turn.started':
        turns.set(str(b.turn_id), { at: dayOf(e), meeting: e.meeting_id, member: who(b.member_id),
          paidBy: b.paid_by_member_id ? who(b.paid_by_member_id) : null, savings: 0, repayment: 0, fine: 0, confirmed: false })
        break
      case 'turn.recorded': {
        const t = turns.get(str(b.turn_id))
        if (t) Object.assign(t, { savings: num(b.savings), repayment: num(b.repayment), fine: num(b.fine) })
        break
      }
      case 'turn.confirmed': {
        const t = turns.get(str(b.turn_id))
        if (t) t.confirmed = true
        break
      }
      case 'turn.corrected': {
        const t = turns.get(str(b.turn_id))
        const field = str(b.field)
        if (t && (field === 'savings' || field === 'repayment' || field === 'fine')) t[field] = num(b.amount)
        break
      }
      case 'group_transaction.added':
      case 'bank_transaction.recorded':
        rows.set(str(b.row_id), { at: dayOf(e), meeting: e.meeting_id, kind: str(b.kind), amount: num(b.amount),
          detail: [str(b.purpose), str(b.mode), str(b.reference)].filter(Boolean).join(' / '), confirmed: null })
        break
      case 'group_transaction.answered':
      case 'bank_transaction.answered': {
        const r = rows.get(str(b.row_id))
        if (r) r.confirmed = yes(b.said)
        break
      }
      case 'loan_request.made':
        extra.push([dayOf(e), e.meeting_id ?? '', 'loan_request', who(b.member_id), '', '', '', String(num(b.amount)),
          `${str(b.purpose)} (${num(b.period_months)} mahine)`, ''])
        break
      case 'cash.counted':
        extra.push([dayOf(e), e.meeting_id ?? '', 'cash_counted', '', '', '', '', String(num(b.counted)), str(b.reason), ''])
        break
      case 'utterance.recorded':
        extra.push([dayOf(e), e.meeting_id ?? '', `baatcheet:${str(b.kind) || 'discussion'}`,
          b.member_id ? who(b.member_id) : '', '', '', '', '', str(b.text), ''])
        break
      default:
        break
    }
  }

  return { turns: [...turns.values()], rows: [...rows.values()], extra }
}

export function transferCsv(events: CarriedEvent[], names: Names): string {
  const { turns, rows, extra } = replay(events, names)
  const lines: (string | number)[][] = [HEAD]
  for (const t of turns) {
    lines.push([t.at, t.meeting ?? '', 'turn', t.member, t.savings, t.repayment, t.fine, t.savings + t.repayment + t.fine,
      t.paidBy ? `paid by ${t.paidBy}` : '', t.confirmed ? 'haan' : 'baaki'])
  }
  for (const r of rows) {
    lines.push([r.at, r.meeting ?? '', r.kind, '', '', '', '', r.amount, r.detail,
      r.confirmed === null ? 'baaki' : r.confirmed ? 'haan' : 'nahi'])
  }
  lines.push(...extra)
  return lines.map((l) => l.map(cell).join(',')).join('\r\n') + '\r\n'
}

/** What the admin hears and sees before keeping it: turns, how many she said "haan" to, and their rupees. */
export function transferTotals(events: CarriedEvent[]): { turns: number; confirmed: number; rupees: number; said: number } {
  const { turns } = replay(events, {})
  const kept = turns.filter((t) => t.confirmed)
  return {
    turns: turns.length,
    confirmed: kept.length,
    rupees: kept.reduce((s, t) => s + t.savings + t.repayment + t.fine, 0),
    said: events.filter((e) => e.type === 'utterance.recorded').length,
  }
}
