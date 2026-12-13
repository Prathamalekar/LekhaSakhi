// Group money (section 5 & docs/ANDROID_APP.md section 11.1): grants, receipts, expenses,
// VO repayments, bank deposits/withdrawals — read back before "haan".
import { Check, Landmark, PiggyBank, Receipt, Undo2, Volume2, Wallet, X, type LucideIcon } from 'lucide-react'
import { useState } from 'react'
import { AppShell, PageTitle } from '../../components/AppShell'
import { Badge, Button, Card, ErrorNote, Field, inputClass, rupees } from '../../components/ui'
import { groupMoneyBody, INSTITUTIONS, isWhole as whole, NEEDS_PURPOSE } from '../../flow/meetingExtras'
import * as meetingStore from '../../store/meeting'
import type { GroupTransaction, Id } from '../../store/types'
import { shown } from '../../store/types'
import { VoiceAsk } from '../../components/VoiceAsk'
import { moneyHeard } from '../../flow/voiceMeeting'
import { groupMoneyLine, say, type GroupMoneyKind, type Line } from '../../voice/readback'
import type { Listener, Speaker } from '../../voice/types'
import { HaanCard } from '../me/HaanCard'
import { t as tt } from '../../i18n'

const KINDS: Array<[GroupMoneyKind, string, LucideIcon, 'in' | 'out']> = [
  ['grant', 'Anudaan mila (grant)', PiggyBank, 'in'],
  ['other_receipt', 'Aur aamdani', Receipt, 'in'],
  ['expense', 'Samooh ka kharch', Wallet, 'out'],
  ['vo_repayment', 'VO / bank ki kisht', Undo2, 'out'],
  ['bank_deposit', 'Nakad bank mein jama', Landmark, 'out'],
  ['bank_withdrawal', 'Bank se nikaala', Landmark, 'in'],
]

export function GroupMoney({ groupName, meetingId, speaker, listener = null, said, onSaid, onBack, onDone }: {
  groupName: string
  meetingId: Id
  speaker: Speaker
  listener?: Listener | null
  /** What she told Sakhi ("do hazaar bank mein jama kiye"): read at once, then her "haan". */
  said?: string
  /** Called once her sentence is used, so the screen opened again later does not read it again. */
  onSaid?: () => void
  onBack: () => void
  onDone: () => void
}) {
  const [fromSakhi, setFromSakhi] = useState(said)
  const [kind, setKind] = useState<GroupMoneyKind | null>(null)
  const [amount, setAmount] = useState('')
  const [purpose, setPurpose] = useState('')
  const [institution, setInstitution] = useState('VO')
  const [interest, setInterest] = useState('')
  const [line, setLine] = useState<Line | null>(null)
  const [saved, setSaved] = useState<GroupTransaction | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const body = kind ? groupMoneyBody(kind, amount, purpose, institution, interest) : null

  function reset() {
    setKind(null); setAmount(''); setPurpose(''); setInterest(''); setLine(null); setError(null)
  }

  /** "Do hazaar bank mein jama kiye": the kind and amount filled, then read back for her "haan". */
  function heard(texts: string[]): Line | null {
    setFromSakhi(undefined)          // her sentence is read once: after "haan" the step starts fresh
    onSaid?.()
    const all = texts.map(moneyHeard)
    const got = all.find((h) => h.kind && h.amount) ?? all.find((h) => h.kind) ?? all[0]
    if (!got.kind) return say('vm_money_no_kind')
    if (!got.amount) return say('vm_money_no_amount')
    const why = got.purpose || (got.kind === 'expense' ? 'समूह का खर्चा' : got.kind === 'grant' ? 'अनुदान' : '')
    const b = groupMoneyBody(got.kind, String(got.amount), why, institution, '')
    if (!b) return say('vm_not_heard')
    setSaved(null)
    setKind(got.kind); setAmount(String(got.amount)); setPurpose(why); setInterest('')
    setLine(groupMoneyLine(got.kind, b.amount, { purpose: b.purpose, institution: b.institution, interest: b.interest }))
    return null
  }

  function readBack() {
    if (!body || !kind) return
    const l = groupMoneyLine(kind, body.amount, { purpose: body.purpose, institution: body.institution, interest: body.interest })
    setLine(l)
    if (listener) return               // the haan card reads it and listens
    speaker.cancel()
    void speaker.speak(l)
  }

  async function yes() {
    if (!body) return
    setBusy(true)
    setError(null)
    try {
      setSaved(await meetingStore.addGroupMoney(meetingId, body, 'haan'))
      reset()
      onDone()
    } catch (err) {
      setError(shown(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <AppShell groupName={groupName} meetingBar={{ back: { label: tt('Wapas'), onClick: () => { speaker.cancel(); onBack() } } }}>
      <PageTitle title={tt('Samooh ka paisa')} subtitle={tt('Paisa aaya ya gaya: padh kar sunaya jaayega, phir \'haan\'')} />

      {saved && (
        <Card className="flex items-center gap-3 border-in/40 bg-in-soft">
          <Check className="size-6 shrink-0 text-in" aria-hidden />
          <p className="text-[1.0625rem] font-semibold text-in">
            {saved.status === 'posted'
              ? tt('{0} khaate mein darj.', rupees(saved.amount))
              : tt('{0}: padadhikariyon ki manzoori ka intezaar.', rupees(saved.amount))}
          </p>
        </Card>
      )}

      {!kind && (listener || fromSakhi) && (
        <Card><VoiceAsk prompt={say('vm_money_ask')} speaker={speaker} listener={listener} onHeard={heard} autoStart said={fromSakhi} /></Card>
      )}

      {!kind ? (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          {KINDS.map(([k, label, Icon, way]) => (
            <button
              key={k}
              type="button"
              onClick={() => { setSaved(null); setKind(k) }}
              className="flex min-h-[5rem] items-center gap-3.5 rounded-[1.125rem] border border-line bg-surface px-4 py-3 text-left text-[1.0625rem] font-semibold text-ink shadow-[var(--shadow-card)] transition hover:border-primary/40 hover:bg-sage/25"
            >
              <span className={`flex size-11 shrink-0 items-center justify-center rounded-2xl ${way === 'in' ? 'bg-in-soft text-in' : 'bg-turmeric-soft text-ink'}`}>
                <Icon className="size-6" aria-hidden />
              </span>
              <span className="min-w-0 flex-1">{tt(label)}</span>
              <Badge tone={way === 'in' ? 'green' : 'amber'}>{way === 'in' ? tt('Jama') : tt('Gaya')}</Badge>
            </button>
          ))}
        </div>
      ) : (
        <Card className="space-y-4">
          <p className="text-[1.25rem] font-semibold text-ink">{tt(KINDS.find(([k]) => k === kind)?.[1] ?? '')}</p>
          <Field label={tt('Kitne rupaye (₹)')}>
            <input
              inputMode="numeric"
              value={amount}
              onChange={(e) => { setAmount(e.target.value); setLine(null) }}
              className={`${inputClass} text-[1.5rem] font-bold tabular-nums`}
              placeholder="0"
            />
          </Field>
          {NEEDS_PURPOSE.includes(kind) && (
            <Field label={tt('Kis liye')}>
              <input
                value={purpose}
                onChange={(e) => { setPurpose(e.target.value); setLine(null) }}
                className={inputClass}
                placeholder={kind === 'expense' ? tt('Jaise: register aur pen') : tt('Jaise: SRLM revolving fund')}
              />
            </Field>
          )}
          {kind === 'vo_repayment' && (
            <div className="grid grid-cols-1 items-end gap-4 sm:grid-cols-2">
              <Field label={tt('Kisko')}>
                <select value={institution} onChange={(e) => { setInstitution(e.target.value); setLine(null) }} className={inputClass}>
                  {INSTITUTIONS.map((i) => <option key={i} value={i}>{tt(i)}</option>)}
                </select>
              </Field>
              <Field label={tt('Ismein byaaj (₹)')}>
                <input
                  inputMode="numeric"
                  value={interest}
                  onChange={(e) => { setInterest(e.target.value); setLine(null) }}
                  className={`${inputClass} tabular-nums`}
                  placeholder="0"
                />
              </Field>
            </div>
          )}
          {amount && !whole(amount) && <p className="font-medium text-out">{tt('Sirf poore rupaye likhiye.')}</p>}
          {line && listener && (
            <HaanCard key={line.show} line={line} speaker={speaker} listener={listener}
              onAnswer={async ({ decision }) => { if (decision === 'yes') await yes(); else if (decision === 'no') setLine(null) }} />
          )}
          {line && !listener && (
            <div className="rounded-2xl border-2 border-turmeric bg-turmeric-soft/60 p-4">
              <p className="text-[0.8125rem] font-semibold uppercase tracking-wide text-ink-soft">{tt('Padh kar sunaya')}</p>
              <p lang="hi" className="mt-1 text-[1.1875rem] font-semibold text-ink">{line.speak}</p>
            </div>
          )}
          <ErrorNote>{error}</ErrorNote>
          <div className="flex flex-wrap gap-2.5">
            {!line ? (
              <Button icon={Volume2} disabled={!body} onClick={readBack}>{tt('Padh kar sunaiye')}</Button>
            ) : listener ? null : (
              <>
                <Button icon={Check} disabled={busy} onClick={() => void yes()}>{tt('Haan, sahi hai')}</Button>
                <Button kind="secondary" icon={X} disabled={busy} onClick={() => setLine(null)}>{tt('Badliye')}</Button>
              </>
            )}
            <Button kind="ghost" onClick={reset}>{tt('Doosra chuniye')}</Button>
          </div>
        </Card>
      )}
    </AppShell>
  )
}
