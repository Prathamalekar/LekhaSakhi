// Console Ledger (section 5): dense table on wide screens, cards on mobile,
// wired PDF/CSV reports, BooksCheckCard, Journal, and honest Console FutureActions.
import { Download, FileText, Landmark, PiggyBank, Users, Vault } from 'lucide-react'
import { AppShell, PageTitle, type NavTarget } from '../../components/AppShell'
import { Avatar } from '../../components/Avatar'
import { BooksCheckCard } from '../../components/BooksCheckCard'
import { FutureAction } from '../../components/FutureAction'
import { Journal } from '../../components/Journal'
import { SaveFile } from '../../components/SaveFile'
import { EmptyState } from '../../components/States'
import { Card, rupees, Stat } from '../../components/ui'
import * as meetingStore from '../../store/meeting'
import * as reports from '../../store/reports'
import type { Group, Summary } from '../../store/types'
import type { Speaker } from '../../voice/types'

const PRIMARY_FILE =
  'inline-flex min-h-[3.25rem] items-center gap-2 rounded-2xl bg-primary px-5 py-3 text-[1rem] font-semibold text-surface shadow-[var(--shadow-card)] transition hover:bg-primary-deep disabled:opacity-50'
const SECONDARY_FILE =
  'inline-flex min-h-[3.25rem] items-center gap-2 rounded-2xl border border-line bg-surface px-4 py-3 text-[1rem] font-semibold text-primary shadow-[var(--shadow-card)] transition hover:bg-sage/45 disabled:opacity-50'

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
      <PageTitle
        title="Ledger"
        subtitle={summary ? `Meeting ${summary.meeting.date} ki entries aur sabka hisaab` : 'Sabka hisaab'}
        actions={
          <div className="flex flex-wrap gap-2">
            {summary && (
              <>
                <SaveFile
                  load={() => meetingStore.exportCsv(summary.meeting.id)}
                  name={`meeting-${summary.meeting.number}.csv`}
                  className={PRIMARY_FILE}
                >
                  <Download className="size-5" aria-hidden /> CSV (LokOS-style)
                </SaveFile>
                <SaveFile
                  load={() => reports.minutesPdf(summary.meeting.id)}
                  name={`meeting-${summary.meeting.number}.pdf`}
                  className={SECONDARY_FILE}
                >
                  <FileText className="size-5" aria-hidden /> Baithak ka vivaran (PDF)
                </SaveFile>
              </>
            )}
            <SaveFile load={() => reports.annualAccountsPdf()} name="saal-ka-hisaab.pdf" className={SECONDARY_FILE}>
              <FileText className="size-5" aria-hidden /> Saal ka hisaab (PDF)
            </SaveFile>
          </div>
        }
      />

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        <Stat label="Sadasya" value={group.members.length} icon={Users} />
        <Stat label="Kul bachat" value={rupees(savings)} icon={PiggyBank} tone="amber" />
        <Stat label="Baaki loan" value={rupees(loans)} icon={Landmark} tone="sky" />
      </div>

      <Card className="flex flex-wrap items-center gap-x-3 gap-y-2 text-[1rem]">
        <Vault className="size-6 shrink-0 text-primary" aria-hidden />
        <span className="font-semibold text-ink">Khaata:</span>
        <span className="text-ink-soft">Kul bachat <b className="tabular-nums text-ink">{rupees(group.khata.savings)}</b></span>
        <span className="text-ink-soft">+</span>
        <span className="text-ink-soft">kamaai (byaaj + jurmana) <b className="tabular-nums text-ink">{rupees(group.khata.earnings)}</b></span>
        <span className="text-ink-soft">−</span>
        <span className="text-ink-soft">loan mein <b className="tabular-nums text-ink">{rupees(group.khata.loans_out)}</b></span>
        <span className="text-ink-soft">=</span>
        <span className="rounded-full bg-sage px-3 py-1 font-bold tabular-nums text-primary-deep">
          {rupees(group.khata.available)} dene ke liye
        </span>
      </Card>

      {/* Mobile member balance cards (< md) */}
      <div className="space-y-3 md:hidden">
        {group.members.length === 0 ? (
          <EmptyState icon={Users} title="Abhi koi sadasya nahi" message="Sadasya jodne ke baad unka hisaab yahan dikhega." />
        ) : (
          group.members.map((m) => {
            const t = today.get(m.id)
            return (
              <Card key={m.id} className="space-y-3 p-4">
                <div className="flex items-center gap-3">
                  <Avatar name={m.name_roman} size="sm" />
                  <div className="min-w-0">
                    <p className="truncate text-[1.0625rem] font-semibold text-ink">{m.name_roman}</p>
                    {m.name_devanagari !== m.name_roman && (
                      <p lang="hi" className="truncate text-[0.875rem] text-ink-soft">{m.name_devanagari}</p>
                    )}
                  </div>
                </div>
                <dl className="grid grid-cols-2 gap-2 text-[0.9375rem]">
                  <div className="rounded-xl bg-ivory p-2.5">
                    <dt className="text-[0.8125rem] text-ink-soft">Kul bachat</dt>
                    <dd className="font-bold tabular-nums text-in">{rupees(m.savings_total)}</dd>
                  </div>
                  <div className="rounded-xl bg-ivory p-2.5">
                    <dt className="text-[0.8125rem] text-ink-soft">Baaki loan</dt>
                    <dd className="font-bold tabular-nums text-ink">{rupees(m.loan_principal)}</dd>
                  </div>
                  {t && (
                    <div className="col-span-2 rounded-xl bg-sage/35 p-2.5 text-[0.875rem] text-ink">
                      Is meeting: bachat <b className="tabular-nums">{rupees(t.savings)}</b> · kisht <b className="tabular-nums">{rupees(t.repayment)}</b> · jurmana <b className="tabular-nums">{rupees(t.fine)}</b>
                    </div>
                  )}
                </dl>
              </Card>
            )
          })
        )}
      </div>

      {/* Desktop dense table (>= md) */}
      <Card className="hidden overflow-x-auto p-0 md:block">
        <table className="w-full min-w-[720px] text-left">
          <thead className="bg-ivory text-[0.875rem] font-semibold uppercase tracking-wide text-ink-soft">
            <tr>
              <th className="px-5 py-3">Didi</th>
              <th className="px-3 py-3 text-right">Is meeting: bachat</th>
              <th className="px-3 py-3 text-right">kisht</th>
              <th className="px-3 py-3 text-right">jurmana</th>
              <th className="px-3 py-3 text-right">Kul bachat</th>
              <th className="px-3 py-3 text-right">Baaki loan</th>
              <th className="px-5 py-3 text-right">Agla byaaj</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line text-[1rem]">
            {group.members.map((m) => {
              const t = today.get(m.id)
              return (
                <tr key={m.id} className="hover:bg-sage/25">
                  <td className="px-5 py-3">
                    <span className="flex items-center gap-3">
                      <Avatar name={m.name_roman} size="sm" />
                      <span>
                        <span className="font-semibold text-ink">{m.name_roman}</span>
                        {m.name_devanagari !== m.name_roman && (
                          <span lang="hi" className="ml-2 text-[0.9375rem] text-ink-soft">{m.name_devanagari}</span>
                        )}
                      </span>
                    </span>
                  </td>
                  <td className="px-3 text-right tabular-nums text-ink">{rupees(t?.savings)}</td>
                  <td className="px-3 text-right tabular-nums text-ink">{rupees(t?.repayment)}</td>
                  <td className="px-3 text-right tabular-nums text-ink">{rupees(t?.fine)}</td>
                  <td className="px-3 text-right font-semibold tabular-nums text-in">{rupees(m.savings_total)}</td>
                  <td className="px-3 text-right font-semibold tabular-nums text-ink">{rupees(m.loan_principal)}</td>
                  <td className="px-5 text-right tabular-nums text-ink-soft">{rupees(m.interest_due)}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
        {group.members.length === 0 && <p className="p-6 text-center text-ink-soft">Abhi koi sadasya nahi.</p>}
      </Card>

      <p className="text-[0.9375rem] text-ink-soft">
        Sirf “haan” se pakki hui entries gini jaati hain. Har sudhaar purani entry ko itihaas mein rakhta hai.
      </p>

      {/* Honest FutureAction items for Bank & LokOS console tools */}
      <section className="space-y-2.5">
        <h2 className="text-[1.125rem] font-semibold text-ink">Bank aur LokOS suvidhaayein</h2>
        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
          <FutureAction id="passbook_scan" variant="tile" />
          <FutureAction id="bank_reconcile" variant="tile" />
          <FutureAction id="statement_import" variant="tile" />
          <FutureAction id="lokos_export" variant="tile" />
        </div>
      </section>

      <BooksCheckCard speaker={speaker} />
      <Journal group={group} speaker={speaker} meetingOpen={meetingOpen} />
    </AppShell>
  )
}
