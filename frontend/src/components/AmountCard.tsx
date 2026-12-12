import { Hourglass, TriangleAlert } from 'lucide-react'
import type { Transaction } from '../store/types'
import { rupees } from './ui'

const UNUSUAL: Record<string, string> = {
  savings_not_usual: 'Bachat roz ki rakam se alag hai',
  repayment_above_loan_plus_interest: 'Kisht loan + byaaj se zyada hai',
  not_multiple_of_10: 'Rakam 10 ka guna nahi hai',
  above_max: 'Rakam ₹50,000 se zyada hai',
  no_loan_kisht_to_bachat: 'Inka loan nahi hai, isliye poori rakam bachat mein',
  extra_kisht_to_bachat: 'Kisht loan se zyada thi, baaki rakam bachat mein',
}

/** The pending entry being read back: each amount large, the split under the kisht. */
export function AmountCard({ tx }: { tx: Transaction }) {
  const rows: Array<[string, number, string | null]> = []
  if (tx.savings) rows.push(['Bachat', tx.savings, null])
  if (tx.repayment) {
    const split = tx.split ? `Byaaj ${rupees(tx.split.interest)} + mool ${rupees(tx.split.principal)}` : null
    rows.push(['Kisht', tx.repayment, split])
  }
  if (tx.fine) rows.push(['Jurmana', tx.fine, null])
  return (
    <div className="animate-pop rounded-3xl border-2 border-dashed border-sky-300 bg-sky-50/80 p-5">
      <p className="mb-3 flex items-center gap-2 text-sm font-semibold uppercase tracking-wide text-sky-800">
        <Hourglass className="size-4" aria-hidden /> Abhi save nahi hua · "haan" ke baad hoga
      </p>
      <dl className="space-y-3">
        {rows.map(([label, amount, note]) => (
          <div key={label} className="flex items-baseline justify-between gap-4">
            <dt className="text-xl text-stone-700">{label}{note && <span className="block text-sm text-stone-500">{note}</span>}</dt>
            <dd className="text-4xl font-bold tabular-nums text-stone-900">{rupees(amount)}</dd>
          </div>
        ))}
        {rows.length > 1 && (
          <div className="flex items-baseline justify-between border-t border-sky-200 pt-3">
            <dt className="text-xl font-semibold">Kul</dt>
            <dd className="text-4xl font-black tabular-nums text-emerald-800">{rupees(tx.total)}</dd>
          </div>
        )}
      </dl>
      {tx.split?.shortfall ? <p className="mt-3 text-amber-800">Kisht byaaj se {rupees(tx.split.shortfall)} kam hai.</p> : null}
      {tx.unusual.map((u) => (
        <p key={u} className="mt-2 flex items-center gap-2 text-amber-800"><TriangleAlert className="size-4" aria-hidden /> {UNUSUAL[u] ?? u}</p>
      ))}
    </div>
  )
}
