// "Cut-off sheet" (registry.cutoff_import): an existing group brings in its balances from its paper
// books. One line per member (savings, and a running loan if she has one); each row is then read
// back and confirmed with "haan"; when all are confirmed it goes to the CRP and two office bearers to
// sign. Nothing reaches the books before they sign, and only before the group's first seal.
import { CheckCircle2, FileSpreadsheet, Send, Volume2, X } from 'lucide-react'
import { useState } from 'react'
import { AppShell, PageTitle, type NavTarget } from '../../components/AppShell'
import { Badge, Button, Card, ErrorNote, Field, inputClass } from '../../components/ui'
import { emptyLine, problem, rows, type CutoffLine } from '../../flow/cutoff'
import * as registry from '../../store/console/registry'
import type { Cutoff as CutoffOut, Group } from '../../store/types'
import { shown } from '../../store/types'
import type { Speaker } from '../../voice/types'
import { t as tt } from '../../i18n'

const lastMonthEnd = () => { const d = new Date(); d.setDate(0); return d.toISOString().slice(0, 10) }
const digits = (v: string) => v.replace(/\D/g, '')

export function Cutoff({ group, speaker, onNav, onDone }: {
  group: Group
  speaker: Speaker
  onNav: (target: NavTarget) => void
  onDone: () => void
}) {
  const [date, setDate] = useState(lastMonthEnd())
  const [lines, setLines] = useState<CutoffLine[]>(() => group.members.map((m) => emptyLine(m.id)))
  const [sheet, setSheet] = useState<CutoffOut | null>(null)
  const [note, setNote] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const set = (i: number, patch: Partial<CutoffLine>) => setLines(lines.map((l, j) => (j === i ? { ...l, ...patch } : l)))
  const problems = lines.map((l) => problem(l, date))
  const ready = rows(lines).length > 0 && problems.every((p) => p === null)
  const say = (line: { speak: string; show: string }) => { speaker.cancel(); void speaker.speak(line) }

  async function run(work: () => Promise<void>) {
    setBusy(true)
    setError(null)
    try {
      await work()
    } catch (err) {
      setError(shown(err))
    } finally {
      setBusy(false)
    }
  }

  const name = (id: string) => group.members.find((m) => m.id === id)?.name_roman ?? id

  return (
    <AppShell groupName={group.name} active="settings" onNav={onNav} wide>
      <PageTitle title={tt('Cut-off sheet')} subtitle={tt('Purani kitaab ka hisaab: har didi ki bachat aur chalu loan')}
        actions={<Button kind="ghost" icon={X} onClick={() => void (async () => {
          if (sheet && (sheet.status === 'draft' || sheet.status === 'verifying')) await registry.cancelCutoff(sheet.id).catch(() => null)
          onDone()
        })()}>{tt('Band')}</Button>} />

      {!sheet ? (
        <>
          <Card className="space-y-3">
            <Field label={tt('Kis din tak ka hisaab (cut-off tareekh)')}>
              <input type="date" value={date} onChange={(e) => setDate(e.target.value)} className={inputClass} />
            </Field>
            <p className="text-[0.9375rem] text-ink-soft">{tt('Sirf unhi didiyon ki line bhejein jinki bachat ya loan hai. Har line baad mein padh kar sunayi jaayegi.')}</p>
          </Card>
          <div className="space-y-3">
            {lines.map((l, i) => (
              <Card key={l.memberId} className="space-y-2.5">
                <p className="font-semibold text-ink">{name(l.memberId)}</p>
                <div className="grid grid-cols-2 gap-2.5">
                  <Field label={tt('Zaroori bachat (₹)')}><input inputMode="numeric" value={l.compulsory} onChange={(e) => set(i, { compulsory: digits(e.target.value) })} className={`${inputClass} tabular-nums`} /></Field>
                  <Field label={tt('Apni marzi ki bachat (₹)')}><input inputMode="numeric" value={l.voluntary} onChange={(e) => set(i, { voluntary: digits(e.target.value) })} className={`${inputClass} tabular-nums`} /></Field>
                </div>
                <label className="flex min-h-10 items-center gap-2.5 text-[0.9375rem] font-medium text-ink">
                  <input type="checkbox" className="size-5 accent-primary" checked={l.hasLoan} onChange={(e) => set(i, { hasLoan: e.target.checked })} />
                  {tt('Chalu loan hai')}
                </label>
                {l.hasLoan && (
                  <div className="grid grid-cols-2 gap-2.5 lg:grid-cols-4">
                    <Field label={tt('Loan ki tareekh')}><input type="date" value={l.disbursedOn} onChange={(e) => set(i, { disbursedOn: e.target.value })} className={inputClass} /></Field>
                    <Field label={tt('Rakam (₹)')}><input inputMode="numeric" value={l.amount} onChange={(e) => set(i, { amount: digits(e.target.value) })} className={`${inputClass} tabular-nums`} /></Field>
                    <Field label={tt('Chukaya (₹)')}><input inputMode="numeric" value={l.repaid} onChange={(e) => set(i, { repaid: digits(e.target.value) })} className={`${inputClass} tabular-nums`} /></Field>
                    <Field label={tt('Bakaaya (₹)')}><input inputMode="numeric" value={l.overdue} onChange={(e) => set(i, { overdue: digits(e.target.value) })} className={`${inputClass} tabular-nums`} /></Field>
                    <Field label={tt('Byaaj (% mahina)')}><input inputMode="numeric" value={l.rate} onChange={(e) => set(i, { rate: digits(e.target.value) })} className={`${inputClass} tabular-nums`} /></Field>
                    <Field label={tt('Kul kishtein')}><input inputMode="numeric" value={l.instalments} onChange={(e) => set(i, { instalments: digits(e.target.value) })} className={`${inputClass} tabular-nums`} /></Field>
                    <Field label={tt('Kis liye')}><input value={l.purpose} maxLength={80} onChange={(e) => set(i, { purpose: e.target.value })} className={inputClass} /></Field>
                  </div>
                )}
                {problems[i] && <p className="font-medium text-out">{problems[i]}</p>}
              </Card>
            ))}
          </div>
          <Button icon={FileSpreadsheet} className="w-full" disabled={!ready || busy}
            onClick={() => void run(async () => { const s = await registry.startCutoff({ cutoff_date: date, rows: rows(lines) }); setSheet(s); say(s.totals_line) })}>
            {tt('Sheet bhejiye, phir har line suniye')}
          </Button>
        </>
      ) : (
        <>
          <Card className="space-y-2">
            <div className="flex items-center justify-between gap-2">
              <p className="font-semibold text-ink">{tt('Kul jod')}</p>
              <Badge tone={sheet.status === 'verified' ? 'green' : 'amber'}>{sheet.rows.filter((r) => r.confirmed).length} / {sheet.rows.length} {tt('pakki')}</Badge>
            </div>
            <p className="text-[0.9375rem] text-ink">{sheet.totals_line.show}</p>
          </Card>
          <ul className="space-y-2">
            {sheet.rows.map((r) => (
              <li key={r.row}>
                <Card className="space-y-2">
                  <div className="flex items-start justify-between gap-2">
                    <p className="min-w-0 text-[0.9375rem] text-ink">{r.line.show}</p>
                    {r.confirmed ? <CheckCircle2 className="size-6 shrink-0 text-in" aria-label={tt('pakki')} /> : (
                      <Button kind="ghost" icon={Volume2} className="min-h-10 shrink-0 px-3" ariaLabel={r.line.speak} onClick={() => say(r.line)}>{tt('Suniye')}</Button>
                    )}
                  </div>
                  {!r.confirmed && (
                    <Button className="w-full" disabled={busy}
                      onClick={() => void run(async () => setSheet(await registry.confirmCutoffRow(sheet.id, r.row, 'haan')))}>
                      {tt('Haan, sahi hai')}
                    </Button>
                  )}
                </Card>
              </li>
            ))}
          </ul>
          {sheet.rows.every((r) => r.confirmed) && !sheet.proposal_id && (
            <Button icon={Send} className="w-full" disabled={busy}
              onClick={() => void run(async () => {
                await registry.submitCutoff(sheet.id)
                setNote('CRP aur do padadhikari apne phone par manzoori dein. Uske baad hi hisaab bahi mein jaayega.')
                setSheet({ ...sheet, proposal_id: 'sent' })
              })}>
              {tt('Manzoori ke liye bhejiye')}
            </Button>
          )}
        </>
      )}
      {note && <p className="rounded-xl bg-in-soft px-3 py-2 text-[0.9375rem] font-medium text-in">{note}</p>}
      <ErrorNote>{error}</ErrorNote>
    </AppShell>
  )
}
