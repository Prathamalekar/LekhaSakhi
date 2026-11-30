import { api } from '../api/client'
import type { Group, Summary } from '../api/types'
import { Button, rupees } from '../components/ui'

/** Each member's balances after today, today's confirmed amounts, and the LokOS-style CSV. */
export function Ledger({ group, summary, onBack }: { group: Group; summary: Summary | null; onBack: () => void }) {
  const today = new Map(summary?.members.map((m) => [m.member_id, m]) ?? [])
  return (
    <div className="mx-auto flex max-w-4xl flex-col gap-5 p-6">
      <header className="flex items-center justify-between">
        <div>
          <p className="text-stone-500">{group.name}{summary ? ` · ${summary.meeting.date}` : ''}</p>
          <h1 className="text-3xl font-bold">Ledger</h1>
        </div>
        <Button kind="ghost" onClick={onBack}>← Wapas</Button>
      </header>
      <div className="overflow-x-auto rounded-3xl bg-white p-5 shadow-sm ring-1 ring-stone-200">
        <table className="w-full text-left text-lg">
          <thead className="text-sm uppercase text-stone-500">
            <tr>
              <th className="py-1">Didi</th><th>Aaj bachat</th><th>Aaj kisht</th><th>Aaj jurmana</th>
              <th>Kul bachat</th><th>Baaki loan</th><th>Agla byaaj</th>
            </tr>
          </thead>
          <tbody>
            {group.members.map((m) => {
              const t = today.get(m.id)
              return (
                <tr key={m.id} className="border-t border-stone-100">
                  <td className="py-2">
                    <span className="font-semibold">{m.name_roman}</span>{' '}
                    <span lang="hi" className="text-stone-500">{m.name_devanagari}</span>
                  </td>
                  <td className="tabular-nums">{rupees(t?.savings)}</td>
                  <td className="tabular-nums">{rupees(t?.repayment)}</td>
                  <td className="tabular-nums">{rupees(t?.fine)}</td>
                  <td className="tabular-nums font-semibold">{rupees(m.savings_total)}</td>
                  <td className="tabular-nums font-semibold">{rupees(m.loan_principal)}</td>
                  <td className="tabular-nums text-stone-500">{rupees(m.interest_due)}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <p className="text-stone-500">Sirf "haan" se pakki hui entries gini jaati hain. Har sudhaar purani entry ko itihaas mein rakhta hai.</p>
      {summary && (
        <a href={api.exportUrl(summary.meeting.id)} download
          className="self-start rounded-2xl bg-emerald-700 px-5 py-3 text-lg font-semibold text-white hover:bg-emerald-800">
          ⬇️ CSV download (LokOS-style)
        </a>
      )}
    </div>
  )
}
