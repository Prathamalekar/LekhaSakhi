// Console OfficeBearers (section 5): assign President, Secretary, Treasurer & bind passkeys.
import { ArrowLeft, Fingerprint, Save, Smartphone } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { AppShell, PageTitle, type NavTarget } from '../../components/AppShell'
import { SignPanel } from '../../components/SignPanel'
import { LoadingState } from '../../components/States'
import { Badge, Button, Card, ErrorNote, Field, inputClass } from '../../components/ui'
import { ROLE_LABEL } from '../../flow/approvals'
import * as approvals from '../../store/approvals'
import type { Group, Id, OfficeBearers as Bearers, Proposal, Role } from '../../store/types'
import { ApiError } from '../../store/types'
import type { Speaker } from '../../voice/types'

const ROLES: Role[] = ['president', 'secretary', 'treasurer']

function message(err: unknown): string {
  return err instanceof ApiError || err instanceof approvals.PasskeyError ? err.show : 'Kuch gadbad hui. Dobara koshish kijiye.'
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
      for (const b of ob.office_bearers) if (b.member_id) next[b.role as Role] = b.member_id
      return next
    })
  }, [])
  const load = useCallback(() => approvals.officeBearers().then(show), [show])

  useEffect(() => {
    let alive = true
    approvals.officeBearers().then((ob) => { if (alive) show(ob) }, (err) => { if (alive) setError(message(err)) })
    return () => { alive = false }
  }, [show])

  const chosen = ROLES.every((r) => posts[r]) && new Set(ROLES.map((r) => posts[r])).size === 3

  async function save() {
    setBusy('save')
    setError(null)
    try {
      if (bearers?.locked) setProposal(await approvals.proposeOfficeBearers(posts, resolution.trim()))
      else setBearers(await approvals.setOfficeBearers(posts, resolution.trim()))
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
      const line = await approvals.registerPasskey(personId, navigator.userAgent.includes('Mobile') ? 'phone' : 'computer')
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
      <PageTitle
        title="Padadhikari"
        subtitle="Adhyaksh, Sachiv aur Koshadhyaksh: paise ke har faisle par inka angootha"
        actions={<Button kind="ghost" icon={ArrowLeft} onClick={onBack}>Wapas</Button>}
      />

      {!bearers && !error && <LoadingState label="Padadhikari ki jaankaari load ho rahi hai…" />}

      <Card className="space-y-4">
        <div className="grid grid-cols-1 items-end gap-3.5 sm:grid-cols-3">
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
        {bearers?.locked && (
          <p className="text-[0.9375rem] text-ink-soft">
            Phone jud chuke hain, isliye badlaav ke liye do padadhikari ki manzoori lagegi.
          </p>
        )}
        <Button icon={Save} disabled={!chosen || busy !== null} onClick={() => void save()}>
          {bearers?.locked ? 'Badlaav ka prastaav' : 'Padadhikari chuniye'}
        </Button>
      </Card>

      {proposal && (
        <SignPanel
          key={proposal.id}
          proposal={proposal}
          speaker={speaker}
          onChange={(p) => { setProposal(p); if (p.status === 'executed') void load() }}
        />
      )}

      {bearers && bearers.office_bearers.length > 0 && (
        <section className="grid grid-cols-1 gap-3.5 sm:grid-cols-3">
          {bearers.office_bearers.map((b) => (
            <Card key={b.person_id} className="flex flex-col items-center gap-2.5 text-center">
              <span className={`flex size-14 items-center justify-center rounded-2xl ${b.has_passkey ? 'bg-in-soft text-in' : 'bg-ivory text-ink-soft border border-line'}`}>
                <Smartphone className="size-7" aria-hidden />
              </span>
              <p className="text-[1.125rem] font-semibold text-ink">{b.name}</p>
              <p className="text-[0.9375rem] text-ink-soft">{ROLE_LABEL[b.role]}</p>
              {b.has_passkey ? <Badge tone="green">Phone juda ✓</Badge> : <Badge tone="amber">Phone nahi juda</Badge>}
              <Button
                kind={b.has_passkey ? 'secondary' : 'primary'}
                icon={Fingerprint}
                className="mt-1 w-full"
                disabled={busy !== null || !approvals.passkeysAvailable()}
                onClick={() => void addPhone(b.person_id)}
              >
                {busy === b.person_id ? 'Angootha…' : b.has_passkey ? 'Doosra phone jodiye' : 'Angootha jodiye'}
              </Button>
            </Card>
          ))}
        </section>
      )}

      {!approvals.passkeysAvailable() && (
        <ErrorNote>Is browser mein angootha (passkey) nahi chalta. Chrome, Edge ya Safari mein localhost par kholiye.</ErrorNote>
      )}
      <ErrorNote>{error}</ErrorNote>
      <p className="text-[0.9375rem] text-ink-soft">
        Har padadhikari apne phone par ek baar angootha jodti hai. Ek hi phone par teenon jod sakte hain (demo ke liye).
      </p>
    </AppShell>
  )
}
