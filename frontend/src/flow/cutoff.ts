// The cut-off sheet on the screen: one line per member (her compulsory and voluntary savings, and at
// most one running loan), turned into the rows registry.cutoff_import expects. Pure: no I/O.
export interface CutoffLine {
  memberId: string
  compulsory: string
  voluntary: string
  hasLoan: boolean
  disbursedOn: string
  amount: string
  repaid: string
  overdue: string
  rate: string
  instalments: string
  purpose: string
}

export function emptyLine(memberId: string): CutoffLine {
  return { memberId, compulsory: '', voluntary: '', hasLoan: false, disbursedOn: '', amount: '', repaid: '', overdue: '',
    rate: '', instalments: '', purpose: '' }
}

const int = (v: string) => (v.trim() ? Number(v) : 0)

/** What is wrong with a line, in words she reads, or null. Mirrors the server's checks. */
export function problem(line: CutoffLine, cutoffDate: string): string | null {
  if (!line.hasLoan) return null
  const amount = int(line.amount)
  const repaid = int(line.repaid)
  if (!line.disbursedOn) return 'Loan ki tareekh likhiye'
  if (line.disbursedOn > cutoffDate) return 'Loan ki tareekh cut-off ke baad nahi ho sakti'
  if (amount <= 0) return 'Loan ki rakam likhiye'
  if (repaid > amount) return 'Chukaya hua rakam se zyada nahi ho sakta'
  if (int(line.overdue) > amount - repaid) return 'Bakaaya, baaki loan se zyada nahi ho sakta'
  if (int(line.rate) > 10) return 'Byaaj 10% mahine se zyada nahi'
  const n = int(line.instalments)
  if (n < 1 || n > 240) return 'Kishton ki ginti 1 se 240 tak'
  return null
}

/** The server's rows: only members with something to bring in. */
export function rows(lines: CutoffLine[]): Record<string, unknown>[] {
  return lines.flatMap((l) => {
    const savings: Record<string, number> = {}
    if (int(l.compulsory)) savings.compulsory = int(l.compulsory)
    if (int(l.voluntary)) savings.voluntary = int(l.voluntary)
    const loans = l.hasLoan ? [{
      disbursed_on: l.disbursedOn, amount: int(l.amount), repaid: int(l.repaid),
      outstanding: int(l.amount) - int(l.repaid), overdue: int(l.overdue), rate_percent_per_month: int(l.rate),
      instalments: int(l.instalments), purpose: l.purpose.trim(),
    }] : []
    if (!Object.keys(savings).length && !loans.length) return []
    return [{ member_id: l.memberId, savings, loans }]
  })
}
