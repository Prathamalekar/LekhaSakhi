import { Download, FileText, Landmark, PiggyBank, Users, Vault } from 'lucide-react'
import { SaveFile } from '../../components/SaveFile'
import * as meetingStore from '../../store/meeting'
import * as reports from '../../store/reports'
import type { Group, Summary } from '../../store/types'
import { AppShell, PageTitle, type NavTarget } from '../../components/AppShell'
import { Avatar } from '../../components/Avatar'
import { BooksCheckCard } from '../../components/BooksCheckCard'
import { Journal } from '../../components/Journal'
import type { Speaker } from '../../voice/types'
import { Card, rupees, Stat } from '../../components/ui'

const SECONDARY = 'inline-flex items-center gap-2 rounded-2xl bg-white px-5 py-3 text-lg font-semibold text-emerald-800 ring-1 ring-emerald-200 hover:bg-emerald-50'

/** Each member's balances, the latest meeting's confirmed amounts, and the LokOS-style CSV. */
export function Ledger({ group, summary, onNav, speaker, meetingOpen }: {
  group: Group
  summary: Summary | null
  onNav: (target: NavTarget) => void
  speaker: Speaker
  meetingOpen: boolean
}) {
  const today = new Map(summary?.members.map((m) => [m.member_id, m]) ?? [])
  const savings = group.members.reduce((t, m) => t + m.savings_total, 0)
  const loans = group.members.reduce((t, m) => t + m.loan_principal, 0)
  return (
    <AppShell groupName={group.name} active="ledger" onNav={onNav} wide>
      <PageTitle title="Ledger" subtitle={summary ? `Meeting ${summary.meeting.date} ki entries aur sabka hisaab` : 'Sabka hisaab'}
        actions={<div className="flex flex-wrap gap-2">
          {summary && <>
            <SaveFile load={() => meetingStore.exportCsv(summary.meeting.id)} name={`meeting-${summary.meeting.number}.csv`}
              className="inline-flex items-center gap-2 rounded-2xl bg-emerald-700 px-5 py-3 text-lg font-semibold text-white shadow-lg shadow-emerald-900/20 hover:bg-emerald-800">
              <Download className="size-5" aria-hidden /> CSV (LokOS-style)
            </SaveFile>
            <SaveFile load={() => reports.minutesPdf(summary.meeting.id)} name={`meeting-${summary.meeting.number}.pdf`} className={SECONDARY}>
              <FileText className="size-5" aria-hidden /> Baithak ka vivaran (PDF)
            </SaveFile>
          </>}
          <SaveFile load={() => reports.annualAccountsPdf()} name="saal-ka-hisaab.pdf" className={SECONDARY}>
            <FileText className="size-5" aria-hidden /> Saal ka hisaab (PDF)
          </SaveFile>
        </div>} />
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        <Stat label="Sadasya" value={group.members.length} icon={Users} />
        <Stat label="Kul bachat" value={rupees(savings)} icon={PiggyBank} tone="amber" />
        <Stat label="Baaki loan" value={rupees(loans)} icon={Landmark} tone="sky" />
      </div>
      <Card className="flex flex-wrap items-center gap-x-3 gap-y-2 text-lg">
        <Vault className="size-6 text-violet-700" aria-hidden />
        <span className="font-semibold">Khaata:</span>
        <span>Kul bachat <b className="tabular-nums">{rupees(group.khata.savings)}</b></span>
        <span className="text-stone-400">+</span>
        <span>kamaai (byaaj + jurmana) <b className="tabular-nums">{rupees(group.khata.earnings)}</b></span>
        <span className="text-stone-400">−</span>
        <span>loan mein <b className="tabular-nums">{rupees(group.khata.loans_out)}</b></span>
        <span className="text-stone-400">=</span>
        <span className="rounded-full bg-violet-100 px-3 py-0.5 font-black tabular-nums text-violet-900">{rupees(group.khata.available)} dene ke liye</span>
      </Card>
      <Card className="overflow-x-auto p-0">
        <table className="w-full min-w-[720px] text-left">
          <thead className="bg-stone-50 text-sm uppercase tracking-wide text-stone-500">
            <tr>
              <th className="px-5 py-3">Didi</th>
              <th className="px-3 py-3 text-right">Is meeting: bachat</th><th className="px-3 py-3 text-right">kisht</th><th className="px-3 py-3 text-right">jurmana</th>
              <th className="px-3 py-3 text-right">Kul bachat</th><th className="px-3 py-3 text-right">Baaki loan</th><th className="px-5 py-3 text-right">Agla byaaj</th>
            </tr>
          </thead>
          <tbody className="text-lg">
            {group.members.map((m) => {
              const t = today.get(m.id)
              return (
                <tr key={m.id} className="border-t border-stone-100 hover:bg-emerald-50/40">
                  <td className="px-5 py-3">
                    <span className="flex items-center gap-3"><Avatar name={m.name_roman} size="sm" />
                      <span><span className="font-semibold">{m.name_roman}</span>
                        {m.name_devanagari !== m.name_roman && <span lang="hi" className="ml-2 text-stone-500">{m.name_devanagari}</span>}</span>
                    </span>
                  </td>
                  <td className="px-3 text-right tabular-nums">{rupees(t?.savings)}</td>
                  <td className="px-3 text-right tabular-nums">{rupees(t?.repayment)}</td>
                  <td className="px-3 text-right tabular-nums">{rupees(t?.fine)}</td>
                  <td className="px-3 text-right font-semibold tabular-nums">{rupees(m.savings_total)}</td>
                  <td className="px-3 text-right font-semibold tabular-nums">{rupees(m.loan_principal)}</td>
                  <td className="px-5 text-right tabular-nums text-stone-500">{rupees(m.interest_due)}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
        {group.members.length === 0 && <p className="p-6 text-center text-stone-500">Abhi koi sadasya nahi.</p>}
      </Card>
      <p className="text-stone-500">Sirf "haan" se pakki hui entries gini jaati hain. Har sudhaar purani entry ko itihaas mein rakhta hai.</p>
      <BooksCheckCard speaker={speaker} />
      <Journal group={group} speaker={speaker} meetingOpen={meetingOpen} />
    </AppShell>
  )
}
