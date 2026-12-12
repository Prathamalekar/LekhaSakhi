// Her own books on her phone (section 11.2): what each number on Khata and Loan says when she
// taps it. Pure: the lines come from the phrase file, the numbers from the server's answers.
import type { LoanDetail, Position } from '../store/types'
import { countLine, dateLine, say, type Line } from '../voice/readback'

export interface Figure {
  key: string
  /** What the row is called on screen (the line says it with the amount). */
  label: string
  amount: number
  line: Line
}

const LABELS: Record<string, string> = {
  savings_compulsory: 'Zaroori bachat', savings_voluntary: 'Marzi ki bachat', interest_due: 'Byaaj baaki',
  fines_due: 'Jurmaana baaki', dividend: 'Laabhaansh', opening_loan: 'Purane hisaab ka loan',
}

const figure = (key: string, amount: number, line: Line): Figure => ({ key, label: LABELS[key] ?? key, amount, line })

const SAVINGS_ORDER = ['compulsory', 'voluntary']

/** Savings by type, then what she owes and what she is owed; only types the group uses. */
export function khataFigures(p: Position): Figure[] {
  const savings = Object.entries(p.savings as Record<string, number>)
    .sort(([a], [b]) => (SAVINGS_ORDER.indexOf(a) + 1 || 99) - (SAVINGS_ORDER.indexOf(b) + 1 || 99))
    .filter(([type]) => SAVINGS_ORDER.includes(type))
    .map(([type, amount]) => figure(`savings_${type}`, amount, say(`me_savings_${type}`, { amount })))
  const owed: Figure[] = []
  if (p.interest_due) owed.push(figure('interest_due', p.interest_due, say('me_interest_due', { amount: p.interest_due })))
  if (p.fines_due) owed.push(figure('fines_due', p.fines_due, say('me_fines_due', { amount: p.fines_due })))
  if (p.dividend) owed.push(figure('dividend', p.dividend, say('me_dividend', { amount: p.dividend })))
  return [...savings, ...owed]
}

export interface NextInstalment {
  number: number
  dueOn: string
  amount: number
  line: Line
}

/** The first instalment of the loan's current schedule not yet paid in full, and what is left of it. */
export function nextInstalment(loan: LoanDetail): NextInstalment | null {
  if (loan.status !== 'active') return null
  const due = loan.current.find((i) => i.paid_principal < i.principal || i.paid_interest < i.interest)
  if (!due) return null
  const amount = due.principal - due.paid_principal + due.interest - due.paid_interest
  return { number: due.number, dueOn: due.due_on, amount, line: say('me_next_instalment', { date: dateLine(due.due_on), amount }) }
}

/** What she hears for one loan: what is left, the next instalment, and how late if late. */
export function loanLines(loan: LoanDetail): Line[] {
  const lines = [say('me_loan_left', { amount: loan.outstanding })]
  const next = nextInstalment(loan)
  lines.push(next ? next.line : say('me_no_instalment'))
  if (loan.overdue.days_late > 0) lines.push(say('me_late', { days: countLine(loan.overdue.days_late), amount: loan.overdue.amount }))
  return lines
}

/**
 * A loan carried over from the paper books (an opening balance) has no loan record or schedule in
 * the app: what her khata says is left beyond the loans the app knows.
 */
export function openingLoan(khataLoan: number, loans: LoanDetail[]): Figure | null {
  const known = loans.filter((l) => l.status === 'active').reduce((n, l) => n + l.outstanding, 0)
  const amount = khataLoan - known
  return amount > 0 ? figure('opening_loan', amount, say('me_loan_opening', { amount })) : null
}

/** Several lines as one, spoken one after the other. */
export const joined = (lines: Line[]): Line => ({ speak: lines.map((l) => l.speak).join(' '), show: lines.map((l) => l.show).join(' ') })
