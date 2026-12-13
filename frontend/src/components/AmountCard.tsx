// Pending entry read-back card (section 6): each amount on its own large tabular line,
// optional field highlight during correction ("which_field" / "correct_amount"), and clear
// "Abhi save nahi hua · 'haan' ke baad hoga" indicator.
import { Hourglass, TriangleAlert } from 'lucide-react'
import type { Field, Transaction } from '../store/types'
import { rupees } from './ui'
import { t as tt } from '../i18n'

const UNUSUAL: Record<string, string> = {
  savings_not_usual: 'Bachat roz ki rakam se alag hai',
  repayment_above_loan_plus_interest: 'Kisht loan + byaaj se zyada hai',
  not_multiple_of_10: 'Rakam 10 ka guna nahi hai',
  above_max: 'Rakam ₹50,000 se zyada hai',
  no_loan_kisht_to_bachat: 'Inka loan nahi hai, isliye poori rakam bachat mein',
  extra_kisht_to_bachat: 'Kisht loan se zyada thi, baaki rakam bachat mein',
}

export function AmountCard({ tx, highlightField }: { tx: Transaction; highlightField?: Field | null }) {
  const rows: Array<[Field, string, number, string | null]> = []
  if (tx.savings) rows.push(['savings', 'Bachat', tx.savings, null])
  if (tx.repayment) {
    const split = tx.split ? `Byaaj ${rupees(tx.split.interest)} + mool ${rupees(tx.split.principal)}` : null
    rows.push(['repayment', 'Kisht', tx.repayment, split])
  }
  if (tx.fine) rows.push(['fine', 'Jurmana', tx.fine, null])

  return (
    <div className="animate-pop rounded-[1.25rem] border-2 border-dashed border-turmeric bg-surface p-5 shadow-[var(--shadow-card)]">
      <p className="mb-3.5 inline-flex items-center gap-2 rounded-full bg-turmeric-soft px-3 py-1 text-[0.875rem] font-semibold text-ink">
        <Hourglass className="size-4 shrink-0" aria-hidden />
        <span>{tt('Abhi save nahi hua · “haan” ke baad hoga')}</span>
      </p>
      <dl className="space-y-2.5">
        {rows.map(([field, label, amount, note]) => {
          const highlighted = highlightField === field
          return (
            <div
              key={field}
              className={`flex items-baseline justify-between gap-4 rounded-2xl px-3.5 py-2.5 transition ${
                highlighted
                  ? 'border-2 border-turmeric bg-turmeric-soft/75'
                  : 'bg-ivory/75'
              }`}
            >
              <dt className="text-[1.125rem] font-medium text-ink">
                {tt(label)}
                {highlighted && (
                  <span className="ml-2 inline-block rounded-full bg-turmeric px-2 py-0.5 text-[0.75rem] font-semibold text-ink">
                    {tt('Badal rahe hain')}
                  </span>
                )}
                {note && <span className="mt-0.5 block text-[0.875rem] text-ink-soft">{note}</span>}
              </dt>
              <dd className="text-[1.875rem] font-bold tabular-nums text-ink sm:text-[2.25rem]">
                {rupees(amount)}
              </dd>
            </div>
          )
        })}
        {rows.length > 1 && (
          <div className="flex items-baseline justify-between border-t border-line px-3.5 pt-3">
            <dt className="text-[1.125rem] font-semibold text-ink">{tt('Kul jama')}</dt>
            <dd className="text-[2rem] font-bold tabular-nums text-primary sm:text-[2.375rem]">
              {rupees(tx.total)}
            </dd>
          </div>
        )}
      </dl>

      {tx.split?.shortfall ? (
        <p className="mt-3 rounded-xl bg-turmeric-soft px-3.5 py-2 text-[0.9375rem] font-medium text-ink">
          {tt('Kisht byaaj se')} {rupees(tx.split.shortfall)} {tt('kam hai.')}
        </p>
      ) : null}

      {tx.unusual.map((u) => (
        <p key={u} className="mt-2 flex items-start gap-2 rounded-xl bg-turmeric-soft px-3.5 py-2 text-[0.9375rem] font-medium text-ink">
          <TriangleAlert className="mt-0.5 size-4 shrink-0" aria-hidden />
          <span>{UNUSUAL[u] ?? u}</span>
        </p>
      ))}
    </div>
  )
}
