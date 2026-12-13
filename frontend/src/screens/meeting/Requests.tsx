// Requests (docs/ANDROID_APP.md section 11.1): loan and withdrawal requests read back until
// her "haan", rules appraisal spoken, hands counted, approved loan sent to office bearers to sign.
import { Check, CircleHelp, HandCoins, Send, ThumbsDown, ThumbsUp, Volume2, X } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { AppShell, PageTitle } from '../../components/AppShell'
import { EmptyState } from '../../components/States'
import { Badge, Button, Card, ErrorNote, Field, inputClass, rupees, type BadgeTone } from '../../components/ui'
import * as loans from '../../store/loans'
import * as meetingStore from '../../store/meeting'
import type { Appraisal, Id, LoanRequest, Member } from '../../store/types'
import { shown } from '../../store/types'
import { VoiceAsk } from '../../components/VoiceAsk'
import { loanHeard } from '../../flow/voiceMeeting'
import { readBackRequest, say, type Line } from '../../voice/readback'
import { personOf } from '../../voice/parse/names'
import type { Listener, Speaker } from '../../voice/types'
import { HaanCard } from '../me/HaanCard'
import { t as tt } from '../../i18n'

const STATUS: Record<string, [string, BadgeTone]> = {
  draft: ['haan baaki', 'amber'],
  requested: ['nayi', 'primary'],
  appraised: ['jaanch hui', 'primary'],
  approved: ['manzoor', 'green'],
  declined: ['naamanzoor', 'rose'],
  proposed: ['dastakhat baaki', 'amber'],
  disbursed: ['diya gaya', 'green'],
  cancelled: ['radd', 'stone'],
  lapsed: ['samay khatm', 'stone'],
}
const OPEN = new Set(['draft', 'requested', 'appraised', 'approved'])

const whole = (v: string) => /^\d+$/.test(v.trim()) && Number(v) > 0
const count = (v: string) => (/^\d+$/.test(v.trim()) ? Number(v) : 0)

type Draft = { member: Id; kind: 'loan' | 'withdrawal'; amount: string; months: string; purpose: string }
const EMPTY: Draft = { member: '', kind: 'loan', amount: '', months: '12', purpose: '' }

export function Requests({ groupName, meetingId, members, speaker, listener = null, said, onSaid, onBack, onProposed }: {
  groupName: string
  meetingId: Id
  members: Member[]
  speaker: Speaker
  listener?: Listener | null
  /** What she told Sakhi ("Sunita ko das hazaar ka loan chahiye"): the form filled from it at once. */
  said?: string
  /** Called once her sentence is used, so the screen opened again later does not read it again. */
  onSaid?: () => void
  onBack: () => void
  onProposed: () => void
}) {
  const [fromSakhi, setFromSakhi] = useState(said)
  const [list, setList] = useState<LoanRequest[]>([])
  const [draft, setDraft] = useState<Draft>(EMPTY)
  const [asking, setAsking] = useState<{ line: Line; requestId: Id | null } | null>(null)
  const [open, setOpen] = useState<LoanRequest | null>(null)
  const [appraisal, setAppraisal] = useState<Appraisal | null>(null)
  const [hands, setHands] = useState({ yes: '', no: '', abstain: '' })
  const [note, setNote] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const nameOf = (id: Id) => members.find((m) => m.id === id)
  const speak = useCallback((line: Line) => { speaker.cancel(); void speaker.speak(line) }, [speaker])

  const reload = useCallback(async () => {
    setList((await loans.requests()).filter((r) => OPEN.has(r.status)))
  }, [])
  useEffect(() => {
    let alive = true
    loans.requests().then(
      (rows) => { if (alive) setList(rows.filter((r) => OPEN.has(r.status))) },
      (err) => { if (alive) setError(shown(err)) },
    )
    return () => { alive = false }
  }, [])

  async function run(work: () => Promise<void>) {
    setBusy(true)
    setError(null)
    try { await work() } catch (err) { setError(shown(err)) } finally { setBusy(false) }
  }

  const ready = draft.member && whole(draft.amount) && (draft.kind === 'withdrawal' || (whole(draft.months) && draft.purpose.trim()))

  /** "Sunita ko das hazaar, chhe mahine, bhains ke liye": the form filled, then read back at once. */
  function heard(texts: string[]): Line | null {
    setFromSakhi(undefined)          // her sentence is read once: after "haan" the step starts fresh
    onSaid?.()
    const people = members.map((m) => personOf(m))
    const all = texts.map((t) => loanHeard(t, people))
    const got = all.find((h) => h.member && h.amount) ?? all[0]
    const next: Draft = { member: got.member ?? draft.member, kind: 'loan', amount: got.amount ? String(got.amount) : draft.amount,
      months: got.months ? String(got.months) : draft.months, purpose: got.purpose || draft.purpose }
    setDraft(next)
    setAsking(null)
    if (!next.member) return say('vm_loan_no_member')
    if (!whole(next.amount)) return say('vm_loan_no_amount')
    if (!next.purpose.trim()) return say('vm_loan_no_purpose')
    void readBack(next)
    return null
  }

  const readBack = (d: Draft = draft) => run(async () => {
    const m = nameOf(d.member)
    if (!m) return
    if (d.kind === 'loan') {
      const out = await loans.newRequest({
        member_id: m.id,
        amount: Number(d.amount),
        purpose: d.purpose.trim(),
        period_months: Number(d.months),
        category: 'income',
        utterance: '',
      })
      setAsking({ line: out.line, requestId: out.request.id })
      if (!listener) speak(out.line)       // with a mic, the haan card reads it and listens
    } else {
      const line = readBackRequest([m.name_devanagari || m.name_roman, m.name_roman], 'withdrawal', Number(d.amount))
      setAsking({ line, requestId: null })
      if (!listener) speak(line)
    }
  })

  const answer = (said: 'haan' | 'nahi') => run(async () => {
    if (!asking) return
    if (asking.requestId) {
      await loans.answer(asking.requestId, said)
      setNote(said === 'haan' ? 'Loan ki arzi samooh ke saamne hai.' : 'Arzi radd ki.')
    } else if (said === 'haan') {
      await meetingStore.requestWithdrawal(meetingId, draft.member, Number(draft.amount))
      setNote('Nikaasi: didi aur padadhikariyon ki manzoori ka intezaar.')
      onProposed()
    }
    setAsking(null)
    setDraft(EMPTY)
    await reload()
  })

  /** A request read back but never answered (she left the screen): "nahi" takes it off the list. */
  const cancel = (r: LoanRequest) => run(async () => {
    await loans.answer(r.id, 'nahi')
    setNote('Arzi radd ki.')
    await reload()
  })

  const check = (r: LoanRequest) => run(async () => {
    setOpen(r)
    const a = await loans.appraise(r.id)
    setAppraisal(a)
    for (const c of a.checks) await speaker.speak({ speak: c.speak, show: c.show })
  })

  const decide = (decision: 'approved' | 'declined') => run(async () => {
    if (!open) return
    const out = await loans.decide(open.id, {
      meeting_id: meetingId,
      decision,
      yes: count(hands.yes),
      no: count(hands.no),
      abstain: count(hands.abstain),
    })
    speak(out.line)
    setOpen(out.request)
    await reload()
  })

  const sendOn = (r: LoanRequest) => run(async () => {
    await loans.proposeDisbursement(r.id, { meeting_id: meetingId, fund_source: 'group_fund', paid_from: 'cash', terms: {} })
    setNote('Loan padadhikariyon ke dastakhat ke liye bheja.')
    setOpen(null)
    setAppraisal(null)
    onProposed()
    await reload()
  })

  return (
    <AppShell groupName={groupName} meetingBar={{ back: { label: tt('Wapas'), onClick: () => { speaker.cancel(); onBack() } } }}>
      <PageTitle title={tt('Loan aur nikaasi ki arzi')} subtitle={tt('Padh kar sunaya jaata hai; samooh faisla karta hai')} />
      {note && (
        <Card className="border-in/40 bg-in-soft">
          <p className="text-[1.0625rem] font-semibold text-in">{tt(note)}</p>
        </Card>
      )}
      <ErrorNote>{error}</ErrorNote>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <Card className="h-fit space-y-4">
          <h2 className="flex items-center gap-2 text-[1.25rem] font-semibold text-ink">
            <HandCoins className="size-5 text-primary" aria-hidden /> {tt('Nayi arzi')}
          </h2>
          {(listener || fromSakhi) && !asking && (
            <VoiceAsk prompt={say('vm_loan_ask')} speaker={speaker} listener={listener} onHeard={heard} said={fromSakhi} label={tt('Bolkar arzi dijiye')} />
          )}
          <Field label={tt('Kaun si didi')}>
            <select value={draft.member} onChange={(e) => { setDraft({ ...draft, member: e.target.value }); setAsking(null) }} className={inputClass}>
              <option value="">{tt('Chuniye')}</option>
              {members.map((m) => <option key={m.id} value={m.id}>{m.name_roman}</option>)}
            </select>
          </Field>
          <div className="grid grid-cols-2 gap-2.5">
            {(['loan', 'withdrawal'] as const).map((k) => (
              <Button key={k} kind={draft.kind === k ? 'primary' : 'secondary'} onClick={() => { setDraft({ ...draft, kind: k }); setAsking(null) }}>
                {k === 'loan' ? tt('Loan') : tt('Bachat se nikaasi')}
              </Button>
            ))}
          </div>
          <div className="grid grid-cols-1 items-end gap-4 sm:grid-cols-2">
            <Field label={tt('Kitne rupaye (₹)')}>
              <input
                inputMode="numeric"
                value={draft.amount}
                onChange={(e) => { setDraft({ ...draft, amount: e.target.value }); setAsking(null) }}
                className={`${inputClass} tabular-nums`}
                placeholder="0"
              />
            </Field>
            {draft.kind === 'loan' && (
              <Field label={tt('Kitne mahine mein lautayengi')}>
                <input
                  inputMode="numeric"
                  value={draft.months}
                  onChange={(e) => setDraft({ ...draft, months: e.target.value })}
                  className={`${inputClass} tabular-nums`}
                />
              </Field>
            )}
          </div>
          {draft.kind === 'loan' && (
            <Field label={tt('Kis kaam ke liye')}>
              <input
                value={draft.purpose}
                onChange={(e) => setDraft({ ...draft, purpose: e.target.value })}
                className={inputClass}
                placeholder={tt('Jaise: bakri khareedna')}
              />
            </Field>
          )}
          {asking && listener ? (
            <HaanCard key={asking.line.show} line={asking.line} speaker={speaker} listener={listener}
              onAnswer={async ({ decision }) => { if (decision) await answer(decision === 'yes' ? 'haan' : 'nahi') }} />
          ) : asking ? (
            <div className="space-y-3 rounded-2xl border-2 border-turmeric bg-turmeric-soft/60 p-4">
              <p lang="hi" className="text-[1.125rem] font-semibold text-ink">{asking.line.speak}</p>
              <div className="flex flex-wrap gap-2.5">
                <Button icon={Check} disabled={busy} onClick={() => void answer('haan')}>{tt('Didi ne kaha haan')}</Button>
                <Button kind="danger" icon={X} disabled={busy} onClick={() => void answer('nahi')}>{tt('Nahi')}</Button>
              </div>
            </div>
          ) : (
            <Button icon={Volume2} className="w-full" disabled={!ready || busy} onClick={() => void readBack()}>
              {tt('Padh kar sunaiye')}
            </Button>
          )}
        </Card>

        <div className="space-y-3">
          {list.length === 0 && (
            <EmptyState icon={HandCoins} title={tt('Abhi koi khuli arzi nahi')} message={tt('Nayi arzi upar ke form se, ya bolkar darj karein.')} />
          )}
          {list.map((r) => {
            const [label, tone] = STATUS[r.status] ?? [r.status, 'stone' as const]
            const isOpen = open?.id === r.id
            return (
              <Card key={r.id} className="space-y-3">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <p className="text-[1.125rem] font-semibold text-ink">
                      {nameOf(r.member_id)?.name_roman ?? tt('Didi')} · <span className="tabular-nums">{rupees(r.amount)}</span>
                    </p>
                    <p className="text-[0.9375rem] text-ink-soft">{r.period_months} {tt('mahine ·')} {r.purpose}</p>
                  </div>
                  <Badge tone={tone}>{tt(label)}</Badge>
                </div>
                {(r.status === 'requested' || r.status === 'appraised') && !isOpen && (
                  <Button kind="secondary" icon={CircleHelp} className="w-full" disabled={busy} onClick={() => void check(r)}>
                    {tt('Niyam jaanchiye, phir haath uthaiye')}
                  </Button>
                )}
                {isOpen && appraisal && (
                  <ul className="space-y-2">
                    {appraisal.checks.map((c) => (
                      <li key={c.key}>
                        <button
                          type="button"
                          aria-label={c.speak}
                          onClick={() => speak({ speak: c.speak, show: c.show })}
                          className="flex min-h-12 w-full items-center gap-3 rounded-xl border border-line bg-ivory px-3.5 py-2.5 text-left"
                        >
                          <Badge tone={c.ok === false ? 'rose' : c.ok ? 'green' : 'stone'}>
                            {c.ok === false ? tt('dhyaan') : c.ok ? tt('theek') : tt('socho')}
                          </Badge>
                          <span className="text-[0.9375rem] text-ink">{c.show}</span>
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
                {isOpen && (open.status === 'requested' || open.status === 'appraised') && (
                  <div className="space-y-3 border-t border-line pt-3">
                    <div className="grid grid-cols-3 gap-2.5">
                      {(['yes', 'no', 'abstain'] as const).map((k) => (
                        <Field key={k} label={k === 'yes' ? tt('Haan') : k === 'no' ? tt('Nahi') : tt('Chup')}>
                          <input
                            inputMode="numeric"
                            value={hands[k]}
                            onChange={(e) => setHands({ ...hands, [k]: e.target.value })}
                            className={`${inputClass} tabular-nums`}
                            placeholder="0"
                          />
                        </Field>
                      ))}
                    </div>
                    <div className="flex flex-wrap gap-2.5">
                      <Button icon={ThumbsUp} disabled={busy} onClick={() => void decide('approved')}>{tt('Samooh ne manzoor kiya')}</Button>
                      <Button kind="danger" icon={ThumbsDown} disabled={busy} onClick={() => void decide('declined')}>{tt('Naamanzoor')}</Button>
                    </div>
                  </div>
                )}
                {r.status === 'draft' && asking?.requestId !== r.id && (
                  <Button kind="secondary" icon={X} className="w-full" disabled={busy} onClick={() => void cancel(r)}>
                    {tt('Yeh arzi radd kijiye')}
                  </Button>
                )}
                {r.status === 'approved' && (
                  <Button icon={Send} className="w-full" disabled={busy} onClick={() => void sendOn(r)}>
                    {tt('Padadhikariyon ko dastakhat ke liye bhejiye')}
                  </Button>
                )}
              </Card>
            )
          })}
        </div>
      </div>
    </AppShell>
  )
}
