// Console Members (section 5): add members with consent, issue phone codes, manage WhatsApp receipts
// and how her messages come (screens/shared/MessageChoices, after her own "haan").
// Every icon button carries a visible text label (never an icon alone).
import { MessageCircle, Smartphone, Trash2, UserCog, UserPlus, Users, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { AppShell, PageTitle, type NavTarget } from '../../components/AppShell'
import { Avatar } from '../../components/Avatar'
import { ConfirmDialog } from '../../components/ConfirmDialog'
import { EmptyState } from '../../components/States'
import { Button, Card, ErrorNote, Field, inputClass, rupees } from '../../components/ui'
import { spaced } from '../../flow/meetingExtras'
import { indianMobile } from '../../flow/phone'
import * as notify from '../../store/console/notify'
import * as phones from '../../store/console/phones'
import * as registry from '../../store/console/registry'
import * as session from '../../store/session'
import type { ConsentNotice, Enrolment, Group, Id, MemberIn, ProfileConflict } from '../../store/types'
import { ApiError } from '../../store/types'
import { say } from '../../voice/readback'
import type { Listener, Speaker } from '../../voice/types'
import { MessageChoices } from '../shared/MessageChoices'
import { t as tt } from '../../i18n'

const EMPTY = { name_roman: '', name_devanagari: '', savings_total: '', loan_principal: '' }

function CodeCard({ made, onClose }: { made: { code: Enrolment; forWhom: string }; onClose: () => void }) {
  const until = new Date(made.code.expires_at).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' })
  return (
    <Card className="space-y-2.5 border-primary/40 bg-sage/45">
      <div className="flex items-start justify-between gap-3">
        <p className="text-[1.0625rem] font-semibold text-ink">{made.forWhom}{tt(': phone jodne ka code')}</p>
        <Button kind="ghost" icon={X} className="min-h-10 px-3" onClick={onClose}>{tt('Band')}</Button>
      </div>
      <p className="text-[2.5rem] font-bold tracking-widest tabular-nums text-primary-deep">{spaced(made.code.code)}</p>
      <p className="text-[0.9375rem] text-ink-soft">{tt('Naye phone mein “Phone jodiye” par yeh daaliye. Ek hi baar,')} {until} {tt('tak.')}</p>
    </Card>
  )
}

function ReceiptsCard({ member, notice, speaker, listener, onClose, onChanged }: {
  member: { id: Id; name_roman: string }
  notice: ConsentNotice | null
  speaker: Speaker
  listener: Listener | null
  onClose: () => void
  onChanged?: () => void
}) {
  const [version, setVersion] = useState<number | undefined>(undefined)
  const [phone, setPhone] = useState('')
  const [saidYes, setSaidYes] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)

  useEffect(() => {
    let alive = true
    notify.phoneOf(member.id).then((p) => { if (alive) { setPhone(p.phone); setVersion(p.version) } }, () => { if (alive) setPhone('') })
    return () => { alive = false }
  }, [member.id])

  const number = indianMobile(phone)
  async function save() {
    if (!number || !notice) return
    setBusy(true)
    setError(null)
    try {
      const held = await notify.saveReceipts(member.id, number, saidYes, notice.version, version)
      if (held) setError('Isi beech kisi aur ne bhi number badla. Upar “Do badlaav takraaye” mein chuniye kaunsa rakhein.')
      setSaved(!held)
      onChanged?.()
    } catch (err) {
      setError(err instanceof ApiError ? err.show : 'Save nahi ho paaya.')
    } finally {
      setBusy(false)
    }
  }

  const purpose = say('consent_purpose_whatsapp_receipts')
  return (
    <Card className="space-y-3.5 border-primary/40 bg-sage/35">
      <div className="flex items-start justify-between gap-3">
        <p className="text-[1.125rem] font-semibold text-ink">{member.name_roman}{tt(': mobile aur WhatsApp raseed')}</p>
        <Button kind="ghost" icon={X} className="min-h-10 px-3" onClick={onClose}>{tt('Band')}</Button>
      </div>
      <Field label={tt('Mobile number')} hint={tt('Isi number par raseed, baithak ki yaad aur balance ki call aayegi.')}>
        <input
          inputMode="tel"
          value={phone}
          placeholder="98765 43210"
          onChange={(e) => { setPhone(e.target.value); setSaved(false) }}
          className={`${inputClass} tabular-nums`}
        />
      </Field>
      {phone.trim() !== '' && !number && <p className="font-medium text-out">{tt('10 ankon ka mobile number likhiye.')}</p>}
      <div className="space-y-2.5 rounded-2xl border border-turmeric/50 bg-turmeric-soft p-4">
        <p lang="hi" className="text-[1rem] text-ink">{purpose.speak}</p>
        <label className="flex min-h-11 items-center gap-3 text-[1rem] font-medium text-ink">
          <input
            type="checkbox"
            className="size-6 accent-primary"
            checked={saidYes}
            onChange={(e) => { setSaidYes(e.target.checked); setSaved(false) }}
          />
          <span>{tt('Didi ne WhatsApp raseed ke liye “haan” kaha')}</span>
        </label>
      </div>
      <ErrorNote>{error}</ErrorNote>
      <Button icon={MessageCircle} className="w-full" disabled={!number || !notice || busy} onClick={() => void save()}>
        {saved ? tt('Save ho gaya') : busy ? tt('Save ho raha hai…') : tt('Save kijiye')}
      </Button>
      <MessageChoices memberId={member.id} speaker={speaker} listener={listener} helping />
    </Card>
  )
}

const FIELD_NAME: Record<string, string> = {
  phones: 'Mobile', name_roman: 'Naam', name_devanagari: 'Naam (Hindi)', nominee_name: 'Nominee', nominee_relation: 'Nominee se rishta',
  relation_name: 'Pati / pita ka naam', date_of_birth: 'Janm tithi', language: 'Bhasha', kyc_id_number: 'Pehchaan number',
}
const valueOf = (v: unknown) => (Array.isArray(v) ? v.join(', ') : v === null || v === '' || v === undefined ? '—' : String(v))

/** `resolve_conflict`: two edits changed the same field of a member's profile; a person chooses. */
function ConflictsCard({ version }: { version: number }) {
  const [rows, setRows] = useState<ProfileConflict[]>([])
  const [error, setError] = useState<string | null>(null)
  const [mine, setMine] = useState(0)

  useEffect(() => {
    let alive = true
    registry.conflicts().then((r) => { if (alive) setRows(r) }, () => { if (alive) setRows([]) })
    return () => { alive = false }
  }, [version, mine])

  async function choose(id: Id, keep: 'current' | 'proposed') {
    setError(null)
    try {
      await registry.resolveConflict(id, keep)
      setMine((v) => v + 1)
    } catch (err) {
      setError(err instanceof ApiError ? err.show : 'Nahi ho paaya.')
    }
  }

  if (!rows.length) return null
  return (
    <Card className="space-y-3 border-turmeric/60 bg-turmeric-soft">
      <p className="text-[1.125rem] font-semibold text-ink">{tt('Do badlaav takraaye: kaunsa rakhein?')}</p>
      {rows.map((c) => (
        <div key={c.id} className="space-y-2 rounded-2xl border border-line bg-surface p-3">
          <p className="font-semibold text-ink">{c.member_name}</p>
          {Object.entries(c.fields).map(([field, v]) => (
            <p key={field} className="text-[0.9375rem] text-ink">
              {FIELD_NAME[field] ?? field}{tt(': abhi')} <b>{valueOf(v.current)}</b>{tt(', naya')} <b>{valueOf(v.proposed)}</b>
            </p>
          ))}
          <div className="flex flex-wrap gap-2">
            <Button kind="secondary" onClick={() => void choose(c.id, 'current')}>{tt('Abhi wala rakhein')}</Button>
            <Button onClick={() => void choose(c.id, 'proposed')}>{tt('Naya rakhein')}</Button>
          </div>
        </div>
      ))}
      <ErrorNote>{error}</ErrorNote>
    </Card>
  )
}

export function Members({ group, speaker, listener, onAdd, onRemove, onNav, onOfficeBearers }: {
  group: Group
  speaker: Speaker
  listener: Listener | null
  onAdd: (member: MemberIn) => Promise<void>
  onRemove: (id: Id) => Promise<void>
  onNav: (target: NavTarget) => void
  onOfficeBearers: () => void
}) {
  const [form, setForm] = useState(EMPTY)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState<ConsentNotice | null>(null)
  const [saidYes, setSaidYes] = useState(false)
  const [made, setMade] = useState<{ code: Enrolment; forWhom: string } | null>(null)
  const [making, setMaking] = useState<Id | null>(null)
  const [receiptsFor, setReceiptsFor] = useState<{ id: Id; name_roman: string } | null>(null)
  const [removing, setRemoving] = useState<{ id: Id; name: string } | null>(null)
  const opened = useRef<HTMLDivElement>(null)
  const [conflictsVersion, setConflictsVersion] = useState(0)

  useEffect(() => {
    if (made || receiptsFor) opened.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, [made, receiptsFor])

  async function code(forWhom: string, make: () => Promise<Enrolment>, key: Id) {
    setMaking(key)
    setError(null)
    try {
      setMade({ code: await make(), forWhom })
    } catch (err) {
      setError(err instanceof ApiError ? err.show : 'Code nahi ban paaya.')
    } finally {
      setMaking(null)
    }
  }

  const groupPhoneCode = () => code('Samooh ka phone', async () => {
    const me = await session.me()
    return phones.makeCode(me.person_id, 'group_phone')
  }, 'group_phone')

  useEffect(() => {
    let alive = true
    session.consentNotice().then((n) => { if (alive) setNotice(n) }, () => { if (alive) setNotice(null) })
    return () => { alive = false }
  }, [])

  const whole = (v: string) => v.trim() === '' || /^\d+$/.test(v.trim())
  const valid = form.name_roman.trim() && whole(form.savings_total) && whole(form.loan_principal) && saidYes && notice

  async function add() {
    if (!valid || !notice) return
    setBusy(true)
    setError(null)
    try {
      await onAdd({
        name_roman: form.name_roman.trim(),
        name_devanagari: form.name_devanagari.trim(),
        savings_total: Number(form.savings_total || 0),
        loan_principal: Number(form.loan_principal || 0),
        consent: { purposes: ['keep_records'], said: 'haan', notice_version: notice.version },
      })
      setForm(EMPTY)
      setSaidYes(false)
    } catch (err) {
      setError(err instanceof ApiError ? err.show : 'Sadasya nahi jud paaya.')
    } finally {
      setBusy(false)
    }
  }

  async function confirmRemove() {
    if (!removing) return
    const target = removing
    setRemoving(null)
    setError(null)
    try {
      await onRemove(target.id)
    } catch (err) {
      setError(err instanceof ApiError ? err.show : 'Hata nahi paaye.')
    }
  }

  return (
    <AppShell groupName={group.name} active="members" onNav={onNav}>
      <PageTitle
        title={tt('Sadasya')}
        subtitle={tt('{0} didi is samooh mein', group.members.length)}
        actions={
          <div className="flex flex-wrap gap-2">
            {group.members.length >= 3 && (
              <Button kind="secondary" icon={UserCog} onClick={onOfficeBearers}>{tt('Padadhikari aur angootha')}</Button>
            )}
            <Button kind="secondary" icon={Smartphone} disabled={making !== null} onClick={() => void groupPhoneCode()}>
              {tt('Samooh ka phone jodiye')}
            </Button>
          </div>
        }
      />

      <ConflictsCard version={conflictsVersion} />

      {/* A card opened from a member's row (her phone code, her WhatsApp) shows here, at the top: the
          page scrolls to it, or on a phone it would open far above where she tapped. */}
      <div ref={opened} className="scroll-mt-28 space-y-5 empty:hidden">
        {made && <CodeCard made={made} onClose={() => setMade(null)} />}
        {receiptsFor && (
          <ReceiptsCard key={receiptsFor.id} member={receiptsFor} notice={notice} speaker={speaker} listener={listener}
            onClose={() => setReceiptsFor(null)} onChanged={() => setConflictsVersion((v) => v + 1)} />
        )}
      </div>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)]">
        <Card className="h-fit space-y-4 animate-pop lg:sticky lg:top-20">
          <h2 className="flex items-center gap-2 text-[1.25rem] font-semibold text-ink">
            <UserPlus className="size-5 text-primary" aria-hidden /> {tt('Naya sadasya jodiye')}
          </h2>
          <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); void add() }}>
            <Field label={tt('Naam (English mein)')}>
              <input
                value={form.name_roman}
                onChange={(e) => setForm({ ...form, name_roman: e.target.value })}
                placeholder={tt('Jaise: Sunita')}
                className={inputClass}
              />
            </Field>
            <Field label={tt('Naam (हिंदी में)')} hint={tt('App isi naam se bulayegi. Khaali chhodne par English naam bola jaayega.')}>
              <input
                lang="hi"
                value={form.name_devanagari}
                onChange={(e) => setForm({ ...form, name_devanagari: e.target.value })}
                placeholder="जैसे: सुनीता"
                className={inputClass}
              />
            </Field>
            <div className="grid grid-cols-1 items-end gap-3.5 sm:grid-cols-2">
              <Field label={tt('Ab tak ki bachat (₹)')}>
                <input
                  inputMode="numeric"
                  value={form.savings_total}
                  placeholder="0"
                  onChange={(e) => setForm({ ...form, savings_total: e.target.value })}
                  className={`${inputClass} tabular-nums`}
                />
              </Field>
              <Field label={tt('Baaki loan (₹)')}>
                <input
                  inputMode="numeric"
                  value={form.loan_principal}
                  placeholder="0"
                  onChange={(e) => setForm({ ...form, loan_principal: e.target.value })}
                  className={`${inputClass} tabular-nums`}
                />
              </Field>
            </div>
            {(!whole(form.savings_total) || !whole(form.loan_principal)) && (
              <p className="font-medium text-out">{tt('Sirf poore rupaye likhiye.')}</p>
            )}
            <div className="space-y-2.5 rounded-2xl border border-turmeric/50 bg-turmeric-soft p-4">
              <p className="font-semibold text-ink">{tt('Pehle didi ko yeh sunaiye')}</p>
              {notice ? (
                <>
                  <p lang="hi" className="text-[1rem] text-ink">{notice.lines[0].speak}</p>
                  <p className="text-[0.9375rem] text-ink-soft">{notice.lines[1]?.show}</p>
                </>
              ) : (
                <p className="text-[0.9375rem] text-ink-soft">{tt('Sahmati ki baat load ho rahi hai…')}</p>
              )}
              <label className="flex min-h-11 items-center gap-3 text-[1rem] font-medium text-ink">
                <input
                  type="checkbox"
                  className="size-6 accent-primary"
                  checked={saidYes}
                  onChange={(e) => setSaidYes(e.target.checked)}
                />
                <span>{tt('Didi ne sunkar “haan” kaha')}</span>
              </label>
            </div>
            <ErrorNote>{error}</ErrorNote>
            <Button type="submit" icon={UserPlus} className="w-full" disabled={!valid || busy}>
              {busy ? tt('Jod rahe hain…') : tt('Jodiye')}
            </Button>
          </form>
        </Card>

        <div className="space-y-3">
          {group.members.length === 0 ? (
            <EmptyState
              icon={Users}
              title={tt('Abhi koi sadasya nahi')}
              message="Baayein form se pehli didi ko jodiye."
            />
          ) : (
            group.members.map((m) => (
              <Card key={m.id} className="space-y-3 animate-fade-up p-4">
                <div className="flex items-center gap-3.5">
                  <Avatar name={m.name_roman} />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-[1.125rem] font-semibold text-ink">
                      {m.name_roman}
                      {m.name_devanagari !== m.name_roman && (
                        <span lang="hi" className="ml-2 text-[1rem] font-normal text-ink-soft">{m.name_devanagari}</span>
                      )}
                    </p>
                    <p className="text-[0.9375rem] text-ink-soft">
                      {tt('Bachat')} <b className="tabular-nums text-in">{rupees(m.savings_total)}</b>
                      {' · '}{tt('Loan')} <b className="tabular-nums text-ink">{rupees(m.loan_principal)}</b>
                      {m.interest_due > 0 && <> {tt('· agla byaaj')} {rupees(m.interest_due)}</>}
                    </p>
                  </div>
                </div>
                <div className="flex flex-wrap gap-2 border-t border-line pt-2.5">
                  <Button
                    kind="secondary"
                    icon={Smartphone}
                    className="min-h-11 px-3.5 py-2 text-[0.9375rem]"
                    disabled={making !== null}
                    onClick={() => void code(m.name_roman, () => phones.codeForMember(m.id, m.name_roman), m.id)}
                  >
                    {tt('Phone code')}
                  </Button>
                  <Button
                    kind="secondary"
                    icon={MessageCircle}
                    className="min-h-11 px-3.5 py-2 text-[0.9375rem]"
                    onClick={() => setReceiptsFor({ id: m.id, name_roman: m.name_roman })}
                  >
                    {tt('WhatsApp')}
                  </Button>
                  <Button
                    kind="ghost"
                    icon={Trash2}
                    className="ml-auto min-h-11 px-3.5 py-2 text-[0.9375rem] text-out hover:bg-out-soft hover:text-out"
                    onClick={() => setRemoving({ id: m.id, name: m.name_roman })}
                  >
                    {tt('Hataiye')}
                  </Button>
                </div>
              </Card>
            ))
          )}
          {group.members.length > 0 && (
            <Button kind="secondary" className="w-full" onClick={() => onNav('home')}>{tt('Ho gaya · Home par jaaiye')}</Button>
          )}
        </div>
      </div>

      <ConfirmDialog
        open={Boolean(removing)}
        title={tt('Sadasya hataayein?')}
        message={removing ? `${removing.name} ko samooh ki soochi se hataana hai?` : ''}
        confirmLabel={tt('Haan, hataiye')}
        cancelLabel={tt('Rehne dijiye')}
        tone="danger"
        onConfirm={() => void confirmRemove()}
        onCancel={() => setRemoving(null)}
      />
    </AppShell>
  )
}
