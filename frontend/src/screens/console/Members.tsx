import { MessageCircle, Smartphone, Trash2, UserCog, UserPlus, Users, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { spaced } from '../../flow/meetingExtras'
import { indianMobile } from '../../flow/phone'
import * as notify from '../../store/console/notify'
import * as phones from '../../store/console/phones'
import * as session from '../../store/session'
import { ApiError } from '../../store/types'
import type { ConsentNotice, Enrolment, Group, Id, MemberIn } from '../../store/types'
import { AppShell, PageTitle, type NavTarget } from '../../components/AppShell'
import { Avatar } from '../../components/Avatar'
import { Button, Card, ErrorNote, Field, inputClass, rupees } from '../../components/ui'
import { say } from '../../voice/readback'

const EMPTY = { name_roman: '', name_devanagari: '', savings_total: '', loan_principal: '' }

/** A code just made: shown once, big, with whom it is for and until when. */
function CodeCard({ made, onClose }: { made: { code: Enrolment; forWhom: string }; onClose: () => void }) {
  const until = new Date(made.code.expires_at).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' })
  return (
    <Card className="space-y-2 bg-emerald-50 ring-emerald-300">
      <div className="flex items-start justify-between gap-3">
        <p className="text-lg font-semibold">{made.forWhom}: phone jodne ka code</p>
        <Button kind="ghost" icon={X} className="px-2" onClick={onClose}><span className="sr-only">Band</span></Button>
      </div>
      <p className="text-5xl font-bold tracking-widest tabular-nums text-emerald-900">{spaced(made.code.code)}</p>
      <p className="text-stone-600">Naye phone mein "Phone jodiye" par yeh daaliye. Ek hi baar, {until} tak.</p>
    </Card>
  )
}

/** Her mobile number, and her "haan" to receipts and reminders on WhatsApp. */
function ReceiptsCard({ member, notice, onClose }: {
  member: { id: Id; name_roman: string }
  notice: ConsentNotice | null
  onClose: () => void
}) {
  const [phone, setPhone] = useState('')
  const [saidYes, setSaidYes] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)

  useEffect(() => {
    let alive = true
    notify.phoneOf(member.id).then((p) => { if (alive) setPhone(p) }, () => { if (alive) setPhone('') })
    return () => { alive = false }
  }, [member.id])

  const number = indianMobile(phone)
  async function save() {
    if (!number || !notice) return
    setBusy(true)
    setError(null)
    try {
      await notify.saveReceipts(member.id, number, saidYes, notice.version)
      setSaved(true)
    } catch (err) {
      setError(err instanceof ApiError ? err.show : 'Save nahi ho paaya.')
    } finally {
      setBusy(false)
    }
  }

  const purpose = say('consent_purpose_whatsapp_receipts')
  return (
    <Card className="space-y-3 bg-emerald-50 ring-emerald-300">
      <div className="flex items-start justify-between gap-3">
        <p className="text-lg font-semibold">{member.name_roman}: mobile aur WhatsApp raseed</p>
        <Button kind="ghost" icon={X} className="px-2" onClick={onClose}><span className="sr-only">Band</span></Button>
      </div>
      <Field label="Mobile number" hint="Isi number par raseed, baithak ki yaad aur balance ki call aayegi.">
        <input inputMode="tel" value={phone} placeholder="98765 43210" onChange={(e) => { setPhone(e.target.value); setSaved(false) }}
          className={`${inputClass} tabular-nums`} />
      </Field>
      {phone.trim() !== '' && !number && <p className="text-rose-700">10 ankon ka mobile number likhiye.</p>}
      <div className="space-y-2 rounded-2xl bg-amber-50 p-4">
        <p lang="hi">{purpose.speak}</p>
        <label className="flex items-center gap-3 text-lg">
          <input type="checkbox" className="size-6" checked={saidYes} onChange={(e) => { setSaidYes(e.target.checked); setSaved(false) }} />
          <span>Didi ne WhatsApp raseed ke liye "haan" kaha</span>
        </label>
      </div>
      <ErrorNote>{error}</ErrorNote>
      <Button icon={MessageCircle} className="w-full" disabled={!number || !notice || busy} onClick={() => void save()}>
        {saved ? 'Save ho gaya' : busy ? 'Save ho raha hai…' : 'Save kijiye'}
      </Button>
    </Card>
  )
}

/** Add the group's members with their opening savings and loan; remove one added by mistake. */
export function Members({ group, onAdd, onRemove, onNav, onOfficeBearers }: {
  group: Group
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
        name_roman: form.name_roman.trim(), name_devanagari: form.name_devanagari.trim(),
        savings_total: Number(form.savings_total || 0), loan_principal: Number(form.loan_principal || 0),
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

  async function remove(id: Id, name: string) {
    if (!window.confirm(`${name} ko samooh se hataayein?`)) return
    setError(null)
    try {
      await onRemove(id)
    } catch (err) {
      setError(err instanceof ApiError ? err.show : 'Hata nahi paaye.')
    }
  }

  return (
    <AppShell groupName={group.name} active="members" onNav={onNav}>
      <PageTitle title="Sadasya" subtitle={`${group.members.length} didi is samooh mein`}
        actions={<div className="flex flex-wrap gap-2">
          {group.members.length >= 3 && <Button kind="secondary" icon={UserCog} onClick={onOfficeBearers}>Padadhikari aur angootha</Button>}
          <Button kind="secondary" icon={Smartphone} disabled={making !== null} onClick={() => void groupPhoneCode()}>Samooh ka phone jodiye</Button>
        </div>} />
      {made && <div className="mb-5"><CodeCard made={made} onClose={() => setMade(null)} /></div>}
      {receiptsFor && <div className="mb-5"><ReceiptsCard key={receiptsFor.id} member={receiptsFor} notice={notice} onClose={() => setReceiptsFor(null)} /></div>}
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)]">
        <Card className="h-fit space-y-4 animate-pop lg:sticky lg:top-24">
          <h2 className="flex items-center gap-2 text-xl font-bold"><UserPlus className="size-5 text-emerald-700" aria-hidden /> Naya sadasya jodiye</h2>
          <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); void add() }}>
            <Field label="Naam (English mein)">
              <input value={form.name_roman} onChange={(e) => setForm({ ...form, name_roman: e.target.value })}
                placeholder="Jaise: Sunita" className={inputClass} />
            </Field>
            <Field label="Naam (हिंदी में)" hint="App isi naam se bulayegi. Khaali chhodne par English naam bola jaayega.">
              <input lang="hi" value={form.name_devanagari} onChange={(e) => setForm({ ...form, name_devanagari: e.target.value })}
                placeholder="जैसे: सुनीता" className={inputClass} />
            </Field>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Ab tak ki bachat (₹)">
                <input inputMode="numeric" value={form.savings_total} placeholder="0"
                  onChange={(e) => setForm({ ...form, savings_total: e.target.value })} className={`${inputClass} tabular-nums`} />
              </Field>
              <Field label="Baaki loan (₹)">
                <input inputMode="numeric" value={form.loan_principal} placeholder="0"
                  onChange={(e) => setForm({ ...form, loan_principal: e.target.value })} className={`${inputClass} tabular-nums`} />
              </Field>
            </div>
            {(!whole(form.savings_total) || !whole(form.loan_principal)) && <p className="text-rose-700">Sirf poore rupaye likhiye.</p>}
            <div className="space-y-2 rounded-2xl bg-amber-50 p-4">
              <p className="font-semibold">Pehle didi ko yeh sunaiye</p>
              {notice ? <>
                <p lang="hi">{notice.lines[0].speak}</p>
                <p className="text-stone-600">{notice.lines[1]?.show}</p>
              </> : <p className="text-stone-500">Sahmati ki baat load ho rahi hai…</p>}
              <label className="flex items-center gap-3 text-lg">
                <input type="checkbox" className="size-6" checked={saidYes} onChange={(e) => setSaidYes(e.target.checked)} />
                <span>Didi ne sunkar "haan" kaha</span>
              </label>
            </div>
            <ErrorNote>{error}</ErrorNote>
            <Button type="submit" icon={UserPlus} className="w-full" disabled={!valid || busy}>{busy ? 'Jod rahe hain…' : 'Jodiye'}</Button>
          </form>
        </Card>

        <div className="space-y-3">
          {group.members.length === 0 ? (
            <Card className="flex flex-col items-center gap-3 py-12 text-center text-stone-500">
              <Users className="size-10" aria-hidden />
              <p className="text-lg">Abhi koi sadasya nahi. Baayein form se pehli didi ko jodiye.</p>
            </Card>
          ) : group.members.map((m) => (
            <Card key={m.id} className="flex animate-fade-up items-center gap-4">
              <Avatar name={m.name_roman} />
              <div className="min-w-0 flex-1">
                <p className="truncate text-xl font-semibold">{m.name_roman}
                  {m.name_devanagari !== m.name_roman && <span lang="hi" className="ml-2 text-lg font-normal text-stone-500">{m.name_devanagari}</span>}
                </p>
                <p className="text-stone-500">
                  Bachat <b className="tabular-nums text-stone-800">{rupees(m.savings_total)}</b>
                  {' · '}Loan <b className="tabular-nums text-stone-800">{rupees(m.loan_principal)}</b>
                  {m.interest_due > 0 && <> · agla byaaj {rupees(m.interest_due)}</>}
                </p>
              </div>
              <Button kind="ghost" icon={Smartphone} className="px-3" disabled={making !== null}
                onClick={() => void code(m.name_roman, () => phones.codeForMember(m.id, m.name_roman), m.id)}>
                <span className="sr-only">Iske phone ka code</span>
              </Button>
              <Button kind="ghost" icon={MessageCircle} className="px-3" onClick={() => setReceiptsFor({ id: m.id, name_roman: m.name_roman })}>
                <span className="sr-only">Mobile aur WhatsApp</span>
              </Button>
              <Button kind="ghost" icon={Trash2} className="px-3 text-rose-600" onClick={() => void remove(m.id, m.name_roman)}>
                <span className="sr-only">Hataiye</span>
              </Button>
            </Card>
          ))}
          {group.members.length > 0 && (
            <Button kind="secondary" className="w-full" onClick={() => onNav('home')}>Ho gaya · Home par jaaiye</Button>
          )}
        </div>
      </div>
    </AppShell>
  )
}
