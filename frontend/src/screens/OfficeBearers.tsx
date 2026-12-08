// The three office bearers and their phones. Each adds a passkey (her fingerprint or screen lock)
// once; after that, changing the posts needs two of them to approve.
import { ArrowLeft, Fingerprint, Save, Smartphone } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { api, ApiError } from '../api/client'
import { createPasskey, PasskeyError, passkeysAvailable } from '../api/passkey'
import type { Group, Id, OfficeBearers as Bearers, Proposal, Role } from '../api/types'
import { AppShell, PageTitle, type NavTarget } from '../components/AppShell'
import { SignPanel } from '../components/SignPanel'
import { Badge, Button, Card, ErrorNote, Field, inputClass } from '../components/ui'
import { ROLE_LABEL } from '../flow/approvals'
import type { Speaker } from '../voice/types'

const ROLES: Role[] = ['president', 'secretary', 'treasurer']

function message(err: unknown): string {
  return err instanceof ApiError || err instanceof PasskeyError ? err.show : 'Kuch gadbad hui. Dobara koshish kijiye.'
}

export function OfficeBearers({ group, speaker, onNav, onBack }: {
  group: Group
  speaker: Speaker
  onNav: (target: NavTarget) => void
  onBack: () => void
}) {
  const [bearers, setBearers] = useState<Bearers | null>(null)
  const [posts, setPosts] = useState<Record<Role, Id>>({ president: '', secretary: '', treasurer: '' })
  const [resolution, setResolution] = useState('')
  const [proposal, setProposal] = useState<Proposal | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const show = useCallback((ob: Bearers) => {
    setBearers(ob)
    setPosts((p) => {
      const next = { ...p }
      for (const b of ob.office_bearers) if (b.member_id) next[b.role] = b.member_id
      return next
    })
  }, [])
  const load = useCallback(() => api.officeBearers().then(show), [show])

  useEffect(() => {
    let alive = true
    api.officeBearers().then((ob) => { if (alive) show(ob) }, (err) => { if (alive) setError(message(err)) })
    return () => { alive = false }
  }, [show])

  const chosen = ROLES.every((r) => posts[r]) && new Set(ROLES.map((r) => posts[r])).size === 3

  async function save() {
    setBusy('save')
    setError(null)
    try {
      if (bearers?.locked) setProposal(await api.proposeOfficeBearers(posts, resolution.trim()))
      else setBearers(await api.setOfficeBearers(posts, resolution.trim()))
    } catch (err) {
      setError(message(err))
    } finally {
      setBusy(null)
    }
  }

  async function addPhone(personId: Id) {
    setBusy(personId)
    setError(null)
    try {
      const options = await api.passkeyOptions(personId)
      const credential = await createPasskey(options)
      const line = await api.addPasskey(personId, credential, navigator.userAgent.includes('Mobile') ? 'phone' : 'computer')
      void speaker.speak(line)
      await load()
    } catch (err) {
      setError(message(err))
    } finally {
      setBusy(null)
    }
  }

  return (
    <AppShell groupName={group.name} active="members" onNav={onNav}>
      <PageTitle title="Padadhikari" subtitle="Adhyaksh, Sachiv aur Koshadhyaksh: paise ke har faisle par inka angootha"
        actions={<Button kind="ghost" icon={ArrowLeft} onClick={onBack}>Wapas</Button>} />

      <Card className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-3">
          {ROLES.map((role) => (
            <Field key={role} label={ROLE_LABEL[role]}>
              <select value={posts[role]} onChange={(e) => setPosts({ ...posts, [role]: e.target.value })} className={inputClass}>
                <option value="">Chuniye…</option>
                {group.members.map((m) => <option key={m.id} value={m.id}>{m.name_roman}</option>)}
              </select>
            </Field>
          ))}
        </div>
        <Field label="Prastaav (resolution)" hint="Jaise: 8 Dec ki baithak ka prastaav 3">
          <input value={resolution} onChange={(e) => setResolution(e.target.value)} className={inputClass} />
        </Field>
        {bearers?.locked && <p className="text-stone-600">Phone jud chuke hain, isliye badlaav ke liye do padadhikari ki manzoori lagegi.</p>}
        <Button icon={Save} disabled={!chosen || busy !== null} onClick={() => void save()}>
          {bearers?.locked ? 'Badlaav ka prastaav' : 'Padadhikari chuniye'}
        </Button>
      </Card>

      {proposal && <SignPanel key={proposal.id} proposal={proposal} speaker={speaker}
        onChange={(p) => { setProposal(p); if (p.status === 'executed') void load() }} />}

      {bearers && bearers.office_bearers.length > 0 && (
        <section className="grid gap-3 sm:grid-cols-3">
          {bearers.office_bearers.map((b) => (
            <Card key={b.person_id} className="flex flex-col items-center gap-2 text-center">
              <Smartphone className={`size-10 ${b.has_passkey ? 'text-emerald-600' : 'text-stone-300'}`} aria-hidden />
              <p className="text-xl font-bold">{b.name}</p>
              <p className="text-stone-500">{ROLE_LABEL[b.role]}</p>
              {b.has_passkey ? <Badge tone="green">Phone juda ✓</Badge> : <Badge tone="amber">Phone nahi juda</Badge>}
              <Button kind={b.has_passkey ? 'secondary' : 'primary'} icon={Fingerprint} disabled={busy !== null || !passkeysAvailable()}
                onClick={() => void addPhone(b.person_id)}>
                {busy === b.person_id ? 'Angootha…' : b.has_passkey ? 'Doosra phone jodiye' : 'Angootha jodiye'}
              </Button>
            </Card>
          ))}
        </section>
      )}

      {!passkeysAvailable() && <ErrorNote>Is browser mein angootha (passkey) nahi chalta. Chrome, Edge ya Safari mein localhost par kholiye.</ErrorNote>}
      <ErrorNote>{error}</ErrorNote>
      <p className="text-stone-500">Har padadhikari apne phone par ek baar angootha jodti hai. Ek hi phone par teenon jod sakte hain (demo ke liye).</p>
    </AppShell>
  )
}
