// "Samooh profile" (registry, federation.linking): the group's LokOS-shaped profile and what LokOS
// still needs, its bylaws in force, its bank accounts (add one: the number is shown masked), and
// linking it to its VO with the code the VO's people give: read back, then linked after "haan".
import { Building2, HandCoins, Landmark, Link2, Plus, Save, ScrollText } from 'lucide-react'
import { useEffect, useState } from 'react'
import { AppShell, PageTitle, type NavTarget } from '../../components/AppShell'
import { LoadingState } from '../../components/States'
import { Badge, Button, Card, ErrorNote, Field, inputClass } from '../../components/ui'
import * as registry from '../../store/console/registry'
import * as fed from '../../store/federation'
import type { Bylaws, CifLoan, Group, GroupBankAccount, GroupProfile as Profile, Line } from '../../store/types'
import { shown } from '../../store/types'
import type { Listener, Speaker } from '../../voice/types'
import { HaanCard } from '../me/HaanCard'
import { t as tt } from '../../i18n'

const FIELD: Record<string, string> = {
  name: 'Naam', shg_type: 'Prakaar', formation_date: 'Banne ki tareekh', promoted_by: 'Kisne banaya',
  address: 'Pata', lgd_code: 'Gaon (LGD)', lokos_code: 'LokOS code', status: 'Sthiti', parent_id: 'VO',
}
const RULE: Record<string, string> = {
  meeting_frequency: 'Baithak kitni baar', compulsory_savings: 'Har baithak bachat (₹)',
  loan_interest_percent_per_month: 'Byaaj (% mahina)', max_loan: 'Sabse bada loan (₹, 0: koi seema nahi)',
  loan_period_months: 'Loan ki avadhi (mahine)', large_loan_from: 'Teeno padadhikari ki manzoori (₹ se)', late_fine: 'Der ka jurmana (₹)',
}
const FREQUENCY: Record<string, string> = { weekly: 'Har hafte', fortnightly: 'Har do hafte', monthly: 'Har mahine' }
const EMPTY_ACCOUNT = { bank_name: '', branch: '', ifsc: '', number: '' }

function VoLink({ groupId, linkedTo, speaker, listener, onLinked }: {
  groupId: string
  linkedTo: string | null
  speaker: Speaker
  listener: Listener | null
  onLinked: () => void
}) {
  const [code, setCode] = useState('')
  const [asking, setAsking] = useState<Line | null>(null)
  const [note, setNote] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const digits = code.replace(/\D/g, '')

  async function check() {
    setError(null)
    setNote(null)
    try {
      setAsking((await registry.checkLink(groupId, digits)).line)
    } catch (err) {
      setError(shown(err))
    }
  }

  async function answer(said: { text?: string; decision?: 'yes' | 'no' }) {
    const words = said.decision === 'yes' ? 'haan' : said.decision === 'no' ? 'nahi' : said.text ?? ''
    const r = await registry.link(groupId, digits, words)
    speaker.cancel()
    void speaker.speak(r.line)
    if (r.result === 'unclear') return
    setAsking(null)
    setNote(r.line.show)
    if (r.result === 'linked') { setCode(''); onLinked() }
  }

  return (
    <Card className="space-y-3">
      <h2 className="flex items-center gap-2 text-[1.125rem] font-semibold text-ink">
        <Link2 className="size-5 text-primary" aria-hidden /> {tt('Gram sangathan (VO) se jodiye')}
      </h2>
      {linkedTo && <p className="text-[0.9375rem] text-ink-soft">{tt('Abhi juda hai:')} <Badge tone="green">{tt('VO')} {linkedTo.slice(-6)}</Badge></p>}
      <p className="text-[0.9375rem] text-ink-soft">
        {tt('VO ke padadhikari apne phone par “Samooh jodne ka code” banate hain. Woh 8 ank ka code yahan daaliye. Judne ke baad VO samooh ka kul hisaab dekh sakta hai, kisi didi ka naam ya jama nahi.')}
      </p>
      {asking ? (
        <HaanCard line={asking} speaker={speaker} listener={listener} onAnswer={answer} onEdit={() => setAsking(null)} />
      ) : (
        <div className="flex gap-2.5">
          <input inputMode="numeric" value={code} placeholder="1234 5678" maxLength={12}
            onChange={(e) => setCode(e.target.value)} className={`${inputClass} tabular-nums tracking-widest`} aria-label={tt('VO ka code')} />
          <Button disabled={digits.length !== 8} onClick={() => void check()}>{tt('Aage')}</Button>
        </div>
      )}
      {note && <p className="rounded-xl bg-in-soft px-3 py-2 text-[0.9375rem] font-medium text-in">{note}</p>}
      <ErrorNote>{error}</ErrorNote>
    </Card>
  )
}

const CIF_STATUS: Record<string, [string, 'green' | 'amber' | 'rose' | 'stone']> = {
  requested: ['VO ke paas', 'amber'], proposed: ['VO mein dastakhat', 'amber'], active: ['Paisa mila', 'green'],
  declined: ['Naamanzoor', 'rose'], closed: ['Chuk gaya', 'stone'],
}

/** CIF (federation.cif): the group asks its VO; the VO's office bearers decide on their own phones. */
function CifAsk({ groupId }: { groupId: string }) {
  const [loans, setLoans] = useState<CifLoan[] | null>(null)
  const [form, setForm] = useState({ amount: '', months: '12', purpose: '' })
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [version, setVersion] = useState(0)

  useEffect(() => {
    let alive = true
    fed.shgCif(groupId).then((r) => { if (alive) setLoans(r.loans) }, (e) => { if (alive) setError(shown(e)) })
    return () => { alive = false }
  }, [groupId, version])

  const amount = /^\d+$/.test(form.amount) ? Number(form.amount) : 0
  const months = /^\d+$/.test(form.months) ? Number(form.months) : 0

  async function ask() {
    setBusy(true)
    setError(null)
    try {
      await fed.askCif(groupId, amount, months, form.purpose.trim())
      setForm({ amount: '', months: '12', purpose: '' })
      setVersion((v) => v + 1)
    } catch (err) {
      setError(shown(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card className="space-y-3">
      <h2 className="flex items-center gap-2 text-[1.125rem] font-semibold text-ink">
        <HandCoins className="size-5 text-primary" aria-hidden /> {tt('VO se CIF loan maangiye')}
      </h2>
      <p className="text-[0.9375rem] text-ink-soft">{tt('Samudayik nivesh nidhi (CIF): VO ke padadhikari apne phone par angoothe se faisla karte hain.')}</p>
      <div className="grid grid-cols-2 gap-2.5">
        <Field label={tt('Kitne rupaye (₹)')}>
          <input inputMode="numeric" value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} className={`${inputClass} tabular-nums`} />
        </Field>
        <Field label={tt('Kitne mahine')}>
          <input inputMode="numeric" value={form.months} onChange={(e) => setForm({ ...form, months: e.target.value })} className={`${inputClass} tabular-nums`} />
        </Field>
      </div>
      <Field label={tt('Kis kaam ke liye')}>
        <input value={form.purpose} onChange={(e) => setForm({ ...form, purpose: e.target.value })} className={inputClass} placeholder={tt('Jaise: dairy ka kaam')} />
      </Field>
      <Button icon={HandCoins} className="w-full" disabled={busy || !amount || !months || !form.purpose.trim()} onClick={() => void ask()}>
        {tt('VO ko bhejiye')}
      </Button>
      <ErrorNote>{error}</ErrorNote>
      {loans?.map((l) => {
        const [label, tone] = CIF_STATUS[l.status] ?? [l.status, 'stone' as const]
        return (
          <div key={l.cif_id} className="flex items-start justify-between gap-3 rounded-xl border border-line bg-ivory px-3.5 py-2.5">
            <div>
              <p className="font-semibold tabular-nums text-ink">₹{l.amount.toLocaleString('en-IN')} · {l.period_months} {tt('mahine')}</p>
              <p className="text-[0.875rem] text-ink-soft">{l.line.show}</p>
            </div>
            <Badge tone={tone}>{tt(label)}</Badge>
          </div>
        )
      })}
    </Card>
  )
}

export function GroupProfile({ group, speaker, listener, onNav }: {
  group: Group
  speaker: Speaker
  listener: Listener | null
  onNav: (target: NavTarget) => void
}) {
  const [profile, setProfile] = useState<Profile | null>(null)
  const [bylaws, setBylaws] = useState<Bylaws | null>(null)
  const [accounts, setAccounts] = useState<GroupBankAccount[]>([])
  const [edit, setEdit] = useState({ address: '', formation_date: '' })
  const [account, setAccount] = useState<typeof EMPTY_ACCOUNT | null>(null)
  const [note, setNote] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [version, setVersion] = useState(0)

  useEffect(() => {
    let alive = true
    Promise.all([registry.profile(group.id), registry.bylawsNow(group.id).catch(() => null), registry.bankAccounts(group.id)])
      .then(([p, b, a]) => {
        if (!alive) return
        setProfile(p)
        setBylaws(b)
        setAccounts(a)
        setEdit({ address: String(p.profile.address ?? ''), formation_date: String(p.profile.formation_date ?? '') })
      }, (e) => { if (alive) setError(shown(e)) })
    return () => { alive = false }
  }, [group.id, version])

  async function run(work: () => Promise<string>) {
    setError(null)
    setNote(null)
    try {
      setNote(await work())
      setVersion((v) => v + 1)
    } catch (err) {
      setError(shown(err))
    }
  }

  const p = profile?.profile ?? {}
  const shownFields = Object.keys(FIELD).filter((k) => p[k] !== undefined && p[k] !== null && p[k] !== '')

  return (
    <AppShell groupName={group.name} active="settings" onNav={onNav}>
      <PageTitle title={tt('Samooh profile')} subtitle={tt('LokOS ke jaisa: naam, gaon, bank khaata, niyam aur VO')} />
      {!profile && !error && <LoadingState label={tt('Profile aa rahi hai…')} />}
      <ErrorNote>{error}</ErrorNote>
      {note && <p className="rounded-xl bg-in-soft px-3 py-2 text-[0.9375rem] font-medium text-in">{note}</p>}

      {profile && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <Card className="space-y-3">
            <h2 className="flex items-center gap-2 text-[1.125rem] font-semibold text-ink">
              <Building2 className="size-5 text-primary" aria-hidden /> {String(p.name ?? group.name)}
            </h2>
            <dl className="divide-y divide-line text-[0.9375rem]">
              {shownFields.map((k) => (
                <div key={k} className="flex justify-between gap-4 py-2">
                  <dt className="text-ink-soft">{tt(FIELD[k])}</dt>
                  <dd className="min-w-0 text-right font-semibold text-ink">{k === 'parent_id' ? `…${String(p[k]).slice(-6)}` : String(p[k])}</dd>
                </div>
              ))}
              {profile.place.length > 0 && (
                <div className="flex justify-between gap-4 py-2">
                  <dt className="text-ink-soft">{tt('Jagah')}</dt>
                  <dd className="min-w-0 text-right font-semibold text-ink">{profile.place.map((x) => x.name).join(', ')}</dd>
                </div>
              )}
            </dl>
            {profile.missing.length > 0 && (
              <p className="rounded-xl bg-turmeric-soft px-3 py-2 text-[0.9375rem] text-ink">
                {tt('LokOS ke liye abhi baaki:')} {profile.missing.map((m) => FIELD[m] ?? m).join(', ')}
              </p>
            )}
            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
              <Field label={tt('Pata')}><input value={edit.address} maxLength={300} onChange={(e) => setEdit({ ...edit, address: e.target.value })} className={inputClass} /></Field>
              <Field label={tt('Banne ki tareekh')}><input type="date" value={edit.formation_date} onChange={(e) => setEdit({ ...edit, formation_date: e.target.value })} className={inputClass} /></Field>
            </div>
            <Button kind="secondary" icon={Save} onClick={() => void run(async () => {
              await registry.updateProfile(group.id, { address: edit.address.trim() || undefined, formation_date: edit.formation_date || undefined,
                reason: 'Console se badla' })
              return 'Profile save ho gayi. Har badlaav itihaas mein rehta hai.'
            })}>{tt('Save kijiye')}</Button>
          </Card>

          <VoLink groupId={group.id} linkedTo={(p.parent_id as string | null) ?? null} speaker={speaker} listener={listener}
            onLinked={() => setVersion((v) => v + 1)} />
          {p.parent_id ? <CifAsk groupId={group.id} /> : null}

          <Card className="space-y-3">
            <h2 className="flex items-center gap-2 text-[1.125rem] font-semibold text-ink">
              <ScrollText className="size-5 text-primary" aria-hidden /> {tt('Niyam (abhi laagu)')}
            </h2>
            {bylaws ? (
              <>
                <dl className="divide-y divide-line text-[0.9375rem]">
                  {Object.entries(RULE).filter(([k]) => bylaws.rules[k] !== undefined && bylaws.rules[k] !== null).map(([k, label]) => (
                    <div key={k} className="flex justify-between gap-4 py-2">
                      <dt className="text-ink-soft">{tt(label)}</dt>
                      <dd className="font-semibold tabular-nums text-ink">{k === 'meeting_frequency' ? FREQUENCY[String(bylaws.rules[k])] ?? String(bylaws.rules[k]) : String(bylaws.rules[k])}</dd>
                    </div>
                  ))}
                </dl>
                <p className="text-[0.875rem] text-ink-soft">{bylaws.effective_from} {tt('se ·')} {bylaws.resolution}</p>
              </>
            ) : <p className="text-[0.9375rem] text-ink-soft">{tt('Abhi niyam nahi likhe gaye.')}</p>}
          </Card>

          <Card className="space-y-3">
            <h2 className="flex items-center gap-2 text-[1.125rem] font-semibold text-ink">
              <Landmark className="size-5 text-primary" aria-hidden /> {tt('Bank khaate')}
            </h2>
            {accounts.length === 0 && <p className="text-[0.9375rem] text-ink-soft">{tt('Abhi koi khaata nahi.')}</p>}
            <ul className="space-y-2">
              {accounts.map((a) => (
                <li key={a.id} className="flex items-center justify-between gap-2 rounded-xl border border-line bg-ivory px-3 py-2">
                  <span className="min-w-0 text-[0.9375rem] text-ink">{a.bank_name}, {a.branch} · {a.masked_number}</span>
                  {a.is_primary && <Badge tone="green">{tt('Mukhya')}</Badge>}
                </li>
              ))}
            </ul>
            {account ? (
              <div className="space-y-2.5">
                <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                  <Field label={tt('Bank')}><input value={account.bank_name} onChange={(e) => setAccount({ ...account, bank_name: e.target.value })} className={inputClass} /></Field>
                  <Field label={tt('Shaakha')}><input value={account.branch} onChange={(e) => setAccount({ ...account, branch: e.target.value })} className={inputClass} /></Field>
                  <Field label={tt('IFSC')}><input value={account.ifsc} maxLength={11} onChange={(e) => setAccount({ ...account, ifsc: e.target.value.toUpperCase() })} className={`${inputClass} uppercase`} /></Field>
                  <Field label={tt('Khaata number')}><input inputMode="numeric" value={account.number} maxLength={24} onChange={(e) => setAccount({ ...account, number: e.target.value.replace(/\D/g, '') })} className={`${inputClass} tabular-nums`} /></Field>
                </div>
                <div className="flex gap-2.5">
                  <Button className="flex-1" disabled={!account.bank_name || !account.branch || account.ifsc.length !== 11 || account.number.length < 9}
                    onClick={() => void run(async () => { await registry.addBankAccount(group.id, account); setAccount(null); return 'Khaata jud gaya.' })}>
                    {tt('Jodiye')}
                  </Button>
                  <Button kind="ghost" onClick={() => setAccount(null)}>{tt('Band')}</Button>
                </div>
              </div>
            ) : (
              <Button kind="secondary" icon={Plus} onClick={() => setAccount(EMPTY_ACCOUNT)}>{tt('Bank khaata jodiye')}</Button>
            )}
          </Card>
        </div>
      )}
    </AppShell>
  )
}
