// Bank and LokOS tools in the console's Ledger (bank, integrations/lokos):
// - Passbook scan: a photo is read row by row; each row is read back and kept only after "haan".
// - Statement: the bank's CSV statement; each row is stored once, however often it is imported.
// - Bank milan: the reconciliation for a period: matched rows, what is in one side and not the other.
// - LokOS files: the cut-off and profiles workbooks, and this meeting's.
import { Camera, Download, FileUp, Scale, Volume2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { SaveFile } from '../../components/SaveFile'
import { Badge, Button, Card, ErrorNote, Field, inputClass, rupees } from '../../components/ui'
import * as bank from '../../store/console/bank'
import type { BankAccount, BankRow, Id, Reconciliation } from '../../store/types'
import { shown } from '../../store/types'
import type { Speaker } from '../../voice/types'
import { t as tt } from '../../i18n'

const FILE_BUTTON =
  'inline-flex min-h-[3.25rem] items-center gap-2 rounded-2xl border border-line bg-surface px-4 py-3 text-[1rem] font-semibold text-primary shadow-[var(--shadow-card)] transition hover:bg-sage/45 disabled:opacity-50'

const iso = (d: Date) => d.toISOString().slice(0, 10)
function monthsAgo(n: number): string {
  const d = new Date()
  d.setMonth(d.getMonth() - n)
  return iso(d)
}

function Picker({ label, accept, capture, icon: Icon, disabled, onFile }: {
  label: string
  accept: string
  capture?: boolean
  icon: typeof Camera
  disabled?: boolean
  onFile: (f: File) => void
}) {
  return (
    <label className={`${FILE_BUTTON} cursor-pointer ${disabled ? 'pointer-events-none opacity-50' : ''}`}>
      <Icon className="size-5" aria-hidden />
      {tt(label)}
      <input type="file" accept={accept} capture={capture ? 'environment' : undefined} className="sr-only"
        disabled={disabled}
        onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ''; if (f) onFile(f) }} />
    </label>
  )
}

function RowToConfirm({ row, speaker, onDone }: { row: BankRow; speaker: Speaker; onDone: () => void }) {
  const [error, setError] = useState<string | null>(null)
  const needsSide = !row.direction

  async function answer(said: string, direction?: 'in' | 'out') {
    setError(null)
    try {
      await bank.answerRow(row.id, said, direction)
      onDone()
    } catch (err) {
      setError(shown(err))
    }
  }

  return (
    <li className="space-y-2 rounded-2xl border border-line bg-ivory p-3">
      <div className="flex items-start justify-between gap-2">
        <p className="min-w-0 text-[0.9375rem] text-ink">{row.line?.show ?? `${row.value_date} · ${rupees(row.amount)}`}</p>
        {row.line && (
          <Button kind="ghost" icon={Volume2} className="min-h-10 shrink-0 px-3" ariaLabel={row.line.speak}
            onClick={() => { speaker.cancel(); void speaker.speak(row.line!) }}>{tt('Suniye')}</Button>
        )}
      </div>
      <div className="flex flex-wrap gap-2">
        {needsSide ? (
          <>
            <Button className="flex-1" onClick={() => void answer('haan', 'in')}>{tt('Haan, jama hua')}</Button>
            <Button className="flex-1" onClick={() => void answer('haan', 'out')}>{tt('Haan, nikla')}</Button>
          </>
        ) : (
          <Button className="flex-1" onClick={() => void answer('haan')}>{tt('Haan, sahi hai')}</Button>
        )}
        <Button kind="secondary" onClick={() => void answer('nahi')}>{tt('Nahi')}</Button>
      </div>
      <ErrorNote>{error}</ErrorNote>
    </li>
  )
}

export function BankTools({ speaker, meetingId }: { speaker: Speaker; meetingId: Id | null }) {
  const [accounts, setAccounts] = useState<BankAccount[] | null>(null)
  const [accountId, setAccountId] = useState<Id | null>(null)
  const [waiting, setWaiting] = useState<BankRow[]>([])
  const [period, setPeriod] = useState({ start: monthsAgo(3), end: iso(new Date()) })
  const [result, setResult] = useState<Reconciliation | null>(null)
  const [note, setNote] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [version, setVersion] = useState(0)

  useEffect(() => {
    let alive = true
    bank.accounts().then((a) => {
      if (!alive) return
      setAccounts(a)
      setAccountId((id) => id ?? a.find((x) => x.is_primary)?.id ?? a[0]?.id ?? null)
    }, (e) => { if (alive) setError(shown(e)) })
    return () => { alive = false }
  }, [])

  useEffect(() => {
    let alive = true
    if (accountId) bank.waitingRows(accountId).then((r) => { if (alive) setWaiting(r) }, () => { if (alive) setWaiting([]) })
    return () => { alive = false }
  }, [accountId, version])

  const say = (line?: { speak: string; show: string } | null) => { if (line) { speaker.cancel(); void speaker.speak(line); setNote(line.show) } }

  async function run(work: () => Promise<void>) {
    setBusy(true)
    setError(null)
    setNote(null)
    try {
      await work()
    } catch (err) {
      setError(shown(err))
    } finally {
      setBusy(false)
    }
  }

  const noAccount = accounts !== null && accounts.length === 0

  return (
    <section className="space-y-3">
      <h2 className="text-[1.125rem] font-semibold text-ink">{tt('Bank aur LokOS')}</h2>

      <Card className="space-y-3.5">
        {noAccount ? (
          <p className="text-[0.9375rem] text-ink-soft">{tt('Abhi koi bank khaata nahi. Settings mein “Samooh profile” se bank khaata jodiye.')}</p>
        ) : accounts && accounts.length > 1 ? (
          <Field label={tt('Bank khaata')}>
            <select value={accountId ?? ''} onChange={(e) => { setAccountId(e.target.value); setResult(null) }} className={inputClass}>
              {accounts.map((a) => <option key={a.id} value={a.id}>{a.bank_name} {a.masked_number}{a.is_primary ? tt(' (mukhya)') : ''}</option>)}
            </select>
          </Field>
        ) : accounts?.[0] && (
          <p className="text-[0.9375rem] text-ink-soft">{accounts[0].bank_name} {accounts[0].masked_number} {tt('· bahi mein')} {rupees(accounts[0].book_balance)}</p>
        )}

        <div className="flex flex-wrap gap-2.5">
          <Picker label={busy ? tt('Padh rahe hain…') : tt('Passbook ki photo')} accept="image/*" capture icon={Camera}
            disabled={!accountId || busy}
            onFile={(f) => void run(async () => {
              const r = await bank.passbookPhoto(accountId!, f)
              setNote(`${r.rows.length} nayi entry mili${r.known ? `, ${r.known} pehle se thi` : ''}. Har ek suniye aur “haan” kahiye.`)
              setVersion((v) => v + 1)
            })} />
          <Picker label={tt('Bank statement (CSV)')} accept=".csv,text/csv" icon={FileUp} disabled={!accountId || busy}
            onFile={(f) => void run(async () => { say((await bank.importStatement(accountId!, f)).line); setVersion((v) => v + 1) })} />
        </div>

        {waiting.length > 0 && (
          <div className="space-y-2">
            <p className="flex items-center gap-2 font-semibold text-ink">{tt('Passbook ki entries')} <Badge tone="amber">{waiting.length} {tt('baaki')}</Badge></p>
            <ul className="space-y-2">
              {waiting.map((r) => <RowToConfirm key={r.id} row={r} speaker={speaker} onDone={() => setVersion((v) => v + 1)} />)}
            </ul>
          </div>
        )}
      </Card>

      <Card className="space-y-3">
        <p className="flex items-center gap-2 font-semibold text-ink"><Scale className="size-5 text-primary" aria-hidden /> {tt('Bank milan')}</p>
        <div className="grid grid-cols-2 gap-2.5">
          <Field label={tt('Se')}><input type="date" value={period.start} onChange={(e) => setPeriod({ ...period, start: e.target.value })} className={inputClass} /></Field>
          <Field label={tt('Tak')}><input type="date" value={period.end} onChange={(e) => setPeriod({ ...period, end: e.target.value })} className={inputClass} /></Field>
        </div>
        <Button icon={Scale} className="w-full" disabled={!accountId || busy}
          onClick={() => void run(async () => { const r = await bank.reconcile(accountId!, period.start, period.end); setResult(r); say(r.line) })}>
          {tt('Milaan kijiye')}
        </Button>
        {result && (
          <dl className="divide-y divide-line text-[0.9375rem]">
            {([
              ['Bahi mein', rupees(result.book_balance)],
              ['Bank mein', rupees(result.bank_balance)],
              ['Antar', rupees(result.difference)],
              ['Mil gayi entries', String(result.matched.length)],
              ['Bank mein hain, bahi mein nahi', String(result.unmatched_bank.length)],
              ['Bahi mein hain, bank mein nahi', String(result.unmatched_books.length)],
            ] as const).map(([k, v]) => (
              <div key={k} className="flex justify-between gap-4 py-2"><dt className="text-ink-soft">{tt(k)}</dt><dd className="font-semibold tabular-nums text-ink">{v}</dd></div>
            ))}
          </dl>
        )}
      </Card>

      <Card className="space-y-2.5">
        <p className="flex items-center gap-2 font-semibold text-ink"><Download className="size-5 text-primary" aria-hidden /> {tt('LokOS ki files')}</p>
        <div className="flex flex-wrap gap-2.5">
          <SaveFile load={bank.lokosCutoff} name="lokos-cutoff.xlsx" className={FILE_BUTTON}>{tt('Cut-off')}</SaveFile>
          <SaveFile load={bank.lokosProfiles} name="lokos-profiles.xlsx" className={FILE_BUTTON}>{tt('Profiles')}</SaveFile>
          {meetingId && (
            <SaveFile load={() => bank.lokosMeeting(meetingId)} name="lokos-meeting.xlsx" className={FILE_BUTTON}>{tt('Is meeting ki')}</SaveFile>
          )}
        </div>
        <p className="text-[0.875rem] text-ink-soft">{tt('Khaata number chhupe rehte hain. LokOS mein khud upload kijiye.')}</p>
      </Card>

      {note && <p className="rounded-xl bg-in-soft px-3 py-2 text-[0.9375rem] font-medium text-in">{note}</p>}
      <ErrorNote>{error}</ErrorNote>
    </section>
  )
}
