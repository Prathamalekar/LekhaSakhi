// "Abhyaas meeting" (meetings.practice): the group practises a meeting on a copy of its balances.
// Pick a member, say or type what she pays, hear the read-back, say "haan": exactly as in a real
// turn, but nothing reaches the books, no proposal is made, and every line starts with "अभ्यास".
import { CirclePlay, Square, Volume2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { AppShell, PageTitle, type NavTarget } from '../../components/AppShell'
import { Badge, Button, Card, ErrorNote, Field, inputClass, rupees } from '../../components/ui'
import * as practice from '../../store/practice'
import type { Group, Id, Line, Practice as PracticeOut } from '../../store/types'
import { shown } from '../../store/types'
import type { Listener, Speaker } from '../../voice/types'
import { HaanCard } from '../me/HaanCard'
import { t as tt } from '../../i18n'

const EMPTY = { savings: '', repayment: '', fine: '' }
const n = (v: string) => (v ? Number(v) : 0)

export function Practice({ group, speaker, listener, onNav, onDone }: {
  group: Group
  speaker: Speaker
  listener: Listener | null
  onNav: (target: NavTarget) => void
  onDone: () => void
}) {
  const [pm, setPm] = useState<PracticeOut | null>(null)
  const [member, setMember] = useState<Id | null>(null)
  const [amounts, setAmounts] = useState(EMPTY)
  const [asking, setAsking] = useState<Line | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const say = (line?: Line | null) => { if (line) { speaker.cancel(); void speaker.speak(line) } }

  useEffect(() => {
    let alive = true
    practice.start().then((p) => { if (alive) { setPm(p); say(p.line) } }, (e) => { if (alive) setError(shown(e)) })
    return () => { alive = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  async function readBack() {
    if (!pm || !member) return
    setBusy(true)
    setError(null)
    try {
      const p = await practice.turn(pm.id, { member_id: member, savings: n(amounts.savings), repayment: n(amounts.repayment), fine: n(amounts.fine) })
      setPm(p)
      setAsking(p.line ?? null)
    } catch (err) {
      setError(shown(err))
    } finally {
      setBusy(false)
    }
  }

  async function answer(said: { text?: string; decision?: 'yes' | 'no' }) {
    if (!pm) return
    const words = said.decision === 'yes' ? 'haan' : said.decision === 'no' ? 'nahi' : said.text ?? ''
    const p = await practice.confirm(pm.id, words)
    setPm(p)
    say(p.line)
    if (!p.waiting) {
      setAsking(null)
      setMember(null)
      setAmounts(EMPTY)
    }
  }

  async function end() {
    if (pm && pm.status === 'open') {
      try { say((await practice.end(pm.id)).line) } catch { /* already ended: nothing to undo */ }
    }
    onDone()
  }

  const name = (id: Id) => group.members.find((m) => m.id === id)?.name_roman ?? id
  const ready = Boolean(member) && (n(amounts.savings) + n(amounts.repayment) + n(amounts.fine)) > 0

  return (
    <AppShell groupName={group.name} active="home" onNav={onNav}>
      <PageTitle title={tt('Abhyaas meeting')} subtitle={tt('Seekhne ke liye: kuch bhi asli bahi mein nahi jaata')}
        actions={<Button kind="secondary" icon={Square} onClick={() => void end()}>{tt('Abhyaas band')}</Button>} />

      <Card className="flex flex-wrap items-center gap-3 border-turmeric/60 bg-turmeric-soft">
        <CirclePlay className="size-6 text-ink" aria-hidden />
        <p className="min-w-0 flex-1 text-[1rem] text-ink">
          {tt('Har baat “अभ्यास” se shuru hogi.')} {pm ? tt('{0} baari · {1} jama (abhyaas)', pm.turns, rupees(pm.collected)) : tt('Shuru ho raha hai…')}
        </p>
        {pm && <Badge tone="amber">{tt('Abhyaas')}</Badge>}
      </Card>

      {asking ? (
        <HaanCard line={asking} speaker={speaker} listener={listener} onAnswer={answer}
          onEdit={() => { setAsking(null) }} />
      ) : pm && (
        <Card className="space-y-4">
          <Field label={tt('Kaun si didi')}>
            <select value={member ?? ''} onChange={(e) => setMember(e.target.value || null)} className={inputClass}>
              <option value="">{tt('Chuniye…')}</option>
              {group.members.map((m) => <option key={m.id} value={m.id}>{m.name_roman}</option>)}
            </select>
          </Field>
          <div className="grid grid-cols-3 gap-2.5">
            {(['savings', 'repayment', 'fine'] as const).map((k) => (
              <Field key={k} label={k === 'savings' ? tt('Bachat (₹)') : k === 'repayment' ? tt('Kisht (₹)') : tt('Jurmana (₹)')}>
                <input inputMode="numeric" value={amounts[k]} placeholder="0"
                  onChange={(e) => setAmounts({ ...amounts, [k]: e.target.value.replace(/\D/g, '') })}
                  className={`${inputClass} tabular-nums`} />
              </Field>
            ))}
          </div>
          <Button icon={Volume2} className="w-full" disabled={!ready || busy} onClick={() => void readBack()}>
            {member ? tt('{0}: padh kar sunaiye', name(member)) : tt('Padh kar sunaiye')}
          </Button>
        </Card>
      )}

      <ErrorNote>{error}</ErrorNote>
    </AppShell>
  )
}
