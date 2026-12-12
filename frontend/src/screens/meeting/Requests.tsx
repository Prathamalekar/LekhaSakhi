// Requests (docs/ANDROID_APP.md section 11.1): a member asks for a loan or a withdrawal. Her
// request is read back until she says "haan"; for a loan the rules' checks are each said aloud,
// the group raises hands, and an approved loan goes to the office bearers to sign. Nothing here
// moves money: a disbursement or a withdrawal is a proposal.
import { ArrowLeft, Check, CircleHelp, HandCoins, Send, ThumbsDown, ThumbsUp, Volume2, X } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { AppShell, PageTitle } from '../../components/AppShell'
import { Badge, Button, Card, ErrorNote, Field, inputClass, rupees } from '../../components/ui'
import * as loans from '../../store/loans'
import * as meetingStore from '../../store/meeting'
import type { Appraisal, Id, LoanRequest, Member } from '../../store/types'
import { shown } from '../../store/types'
import { readBackRequest, type Line } from '../../voice/readback'
import type { Speaker } from '../../voice/types'

const STATUS: Record<string, [string, 'stone' | 'green' | 'amber' | 'sky' | 'rose']> = {
  draft: ['haan baaki', 'amber'], requested: ['nayi', 'sky'], appraised: ['jaanch hui', 'sky'],
  approved: ['manzoor', 'green'], declined: ['naamanzoor', 'rose'], proposed: ['dastakhat baaki', 'amber'],
  disbursed: ['diya gaya', 'green'], cancelled: ['radd', 'stone'], lapsed: ['samay khatm', 'stone'],
}
const OPEN = new Set(['draft', 'requested', 'appraised', 'approved'])

const whole = (v: string) => /^\d+$/.test(v.trim()) && Number(v) > 0
const count = (v: string) => (/^\d+$/.test(v.trim()) ? Number(v) : 0)

type Draft = { member: Id; kind: 'loan' | 'withdrawal'; amount: string; months: string; purpose: string }
const EMPTY: Draft = { member: '', kind: 'loan', amount: '', months: '12', purpose: '' }

export function Requests({ groupName, meetingId, members, speaker, onBack, onProposed }: {
  groupName: string
  meetingId: Id
  members: Member[]
  speaker: Speaker
  onBack: () => void
  onProposed: () => void            // a proposal was made: reload the waiting list
}) {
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
    loans.requests().then((rows) => { if (alive) setList(rows.filter((r) => OPEN.has(r.status))) },
      (err) => { if (alive) setError(shown(err)) })
    return () => { alive = false }
  }, [])

  async function run(work: () => Promise<void>) {
    setBusy(true)
    setError(null)
    try { await work() } catch (err) { setError(shown(err)) } finally { setBusy(false) }
  }

  const ready = draft.member && whole(draft.amount) && (draft.kind === 'withdrawal' || (whole(draft.months) && draft.purpose.trim()))

  /** Step 1: read her request back. A loan is saved as a draft first; a withdrawal is read on the phone. */
  const readBack = () => run(async () => {
    const m = nameOf(draft.member)
    if (!m) return
    if (draft.kind === 'loan') {
      const out = await loans.newRequest({ member_id: m.id, amount: Number(draft.amount), purpose: draft.purpose.trim(),
        period_months: Number(draft.months), category: 'income', utterance: '' })
      setAsking({ line: out.line, requestId: out.request.id })
      speak(out.line)
    } else {
      const line = readBackRequest([m.name_devanagari || m.name_roman, m.name_roman], 'withdrawal', Number(draft.amount))
      setAsking({ line, requestId: null })
      speak(line)
    }
  })

  /** Step 2: her answer. "haan" sends it on; "nahi" cancels it. */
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

  const check = (r: LoanRequest) => run(async () => {
    setOpen(r)
    const a = await loans.appraise(r.id)
    setAppraisal(a)
    for (const c of a.checks) await speaker.speak({ speak: c.speak, show: c.show })
  })

  const decide = (decision: 'approved' | 'declined') => run(async () => {
    if (!open) return
    const out = await loans.decide(open.id, { meeting_id: meetingId, decision, yes: count(hands.yes), no: count(hands.no),
      abstain: count(hands.abstain) })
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
    <AppShell groupName={groupName}>
      <PageTitle title="Loan aur nikaasi ki arzi" subtitle="Padh kar sunaya jaata hai; samooh faisla karta hai"
        actions={<Button kind="ghost" icon={ArrowLeft} onClick={() => { speaker.cancel(); onBack() }}>Wapas</Button>} />
      {note && <Card className="mb-4 bg-emerald-50 ring-emerald-300"><p className="text-lg">{note}</p></Card>}
      <ErrorNote>{error}</ErrorNote>
      <div className="grid gap-5 lg:grid-cols-2">
        <Card className="h-fit space-y-4">
          <h2 className="flex items-center gap-2 text-xl font-bold"><HandCoins className="size-5 text-emerald-700" aria-hidden /> Nayi arzi</h2>
          <Field label="Kaun si didi">
            <select value={draft.member} onChange={(e) => { setDraft({ ...draft, member: e.target.value }); setAsking(null) }} className={inputClass}>
              <option value="">Chuniye</option>
              {members.map((m) => <option key={m.id} value={m.id}>{m.name_roman}</option>)}
            </select>
          </Field>
          <div className="flex gap-2">
            {(['loan', 'withdrawal'] as const).map((k) => (
              <Button key={k} kind={draft.kind === k ? 'primary' : 'secondary'} onClick={() => { setDraft({ ...draft, kind: k }); setAsking(null) }}>
                {k === 'loan' ? 'Loan' : 'Bachat se nikaasi'}
              </Button>
            ))}
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Kitne rupaye">
              <input inputMode="numeric" value={draft.amount} onChange={(e) => { setDraft({ ...draft, amount: e.target.value }); setAsking(null) }}
                className={`${inputClass} tabular-nums`} placeholder="0" />
            </Field>
            {draft.kind === 'loan' && (
              <Field label="Kitne mahine mein lautayengi">
                <input inputMode="numeric" value={draft.months} onChange={(e) => setDraft({ ...draft, months: e.target.value })}
                  className={`${inputClass} tabular-nums`} />
              </Field>
            )}
          </div>
          {draft.kind === 'loan' && (
            <Field label="Kis kaam ke liye">
              <input value={draft.purpose} onChange={(e) => setDraft({ ...draft, purpose: e.target.value })} className={inputClass}
                placeholder="Jaise: bakri khareedna" />
            </Field>
          )}
          {asking ? (
            <div className="space-y-3 rounded-2xl bg-amber-50 p-4">
              <p lang="hi" className="text-xl">{asking.line.speak}</p>
              <div className="flex flex-wrap gap-3">
                <Button icon={Check} disabled={busy} onClick={() => void answer('haan')}>Didi ne kaha haan</Button>
                <Button kind="secondary" icon={X} disabled={busy} onClick={() => void answer('nahi')}>Nahi</Button>
              </div>
            </div>
          ) : (
            <Button icon={Volume2} disabled={!ready || busy} onClick={() => void readBack()}>Padh kar sunaiye</Button>
          )}
        </Card>

        <div className="space-y-3">
          {list.length === 0 && <Card className="text-stone-500">Abhi koi khuli arzi nahi.</Card>}
          {list.map((r) => {
            const [label, tone] = STATUS[r.status] ?? [r.status, 'stone']
            const isOpen = open?.id === r.id
            return (
              <Card key={r.id} className="space-y-3">
                <div className="flex items-center justify-between gap-3">
                  <p className="text-lg font-semibold">{nameOf(r.member_id)?.name_roman ?? 'Didi'} · {rupees(r.amount)}
                    <span className="ml-2 font-normal text-stone-500">{r.period_months} mahine · {r.purpose}</span></p>
                  <Badge tone={tone}>{label}</Badge>
                </div>
                {(r.status === 'requested' || r.status === 'appraised') && !isOpen && (
                  <Button kind="secondary" icon={CircleHelp} disabled={busy} onClick={() => void check(r)}>Niyam jaanchiye, phir haath uthaiye</Button>
                )}
                {isOpen && appraisal && (
                  <ul className="space-y-2">
                    {appraisal.checks.map((c) => (
                      <li key={c.key}>
                        <button type="button" onClick={() => speak({ speak: c.speak, show: c.show })}
                          className="flex w-full items-center gap-3 rounded-xl bg-stone-50 px-3 py-2 text-left">
                          <Badge tone={c.ok === false ? 'rose' : c.ok ? 'green' : 'stone'}>{c.ok === false ? 'dhyaan' : c.ok ? 'theek' : 'socho'}</Badge>
                          <span>{c.show}</span>
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
                {isOpen && (open.status === 'requested' || open.status === 'appraised') && (
                  <div className="space-y-3">
                    <div className="grid grid-cols-3 gap-3">
                      {(['yes', 'no', 'abstain'] as const).map((k) => (
                        <Field key={k} label={k === 'yes' ? 'Haan (haath)' : k === 'no' ? 'Nahi' : 'Chup'}>
                          <input inputMode="numeric" value={hands[k]} onChange={(e) => setHands({ ...hands, [k]: e.target.value })}
                            className={`${inputClass} tabular-nums`} placeholder="0" />
                        </Field>
                      ))}
                    </div>
                    <div className="flex flex-wrap gap-3">
                      <Button icon={ThumbsUp} disabled={busy} onClick={() => void decide('approved')}>Samooh ne manzoor kiya</Button>
                      <Button kind="secondary" icon={ThumbsDown} disabled={busy} onClick={() => void decide('declined')}>Naamanzoor</Button>
                    </div>
                  </div>
                )}
                {r.status === 'approved' && (
                  <Button icon={Send} disabled={busy} onClick={() => void sendOn(r)}>Padadhikariyon ko dastakhat ke liye bhejiye</Button>
                )}
              </Card>
            )
          })}
        </div>
      </div>
    </AppShell>
  )
}
