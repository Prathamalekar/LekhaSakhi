// A new phone (section 12.1): the 8-digit code a CRP or an office bearer made for her (S4), and
// whose phone this is. The phone's key is made here, the code binds it, and it signs in.
// The code works once, for 15 minutes; a wrong one counts against it, so the reason is said plainly.
// Saying the code aloud comes with on-device listening (A6); until then it is typed.
import { KeyRound, Smartphone, Users } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { AppShell, PageTitle } from '../../components/AppShell'
import { Button, Card, ErrorNote, Field, inputClass } from '../../components/ui'
import { APP_VERSION } from '../../store/device'
import * as session from '../../store/session'
import { shown } from '../../store/types'

type Kind = 'personal' | 'group_phone'

const KINDS: Array<[Kind, string, string, typeof Smartphone]> = [
  ['personal', 'Mera apna phone', 'Sirf aapka khata, aur aapke hastakshar', Smartphone],
  ['group_phone', 'Samooh ka phone', 'Baithak isi phone par chalegi', Users],
]

export function Enrol({ onDone }: { onDone: () => void }) {
  const [code, setCode] = useState('')
  const [kind, setKind] = useState<Kind>('personal')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (code.length !== 8) {
      setError('Code mein 8 ank hote hain.')
      return
    }
    setBusy(true)
    setError(null)
    try {
      await session.enrol(code, kind, APP_VERSION)
      await session.signIn()
      onDone()
    } catch (err) {
      setError(shown(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <AppShell>
      <PageTitle title="Phone jodiye" subtitle="CRP ya padadhikari se mila 8 ankon ka code daaliye." />
      <form onSubmit={(e) => void submit(e)} className="flex flex-col gap-5">
        <Card className="flex flex-col gap-4">
          <Field label="Code" hint="Code 15 minute tak, ek hi baar chalta hai.">
            <input
              className={`${inputClass} text-center font-mono text-3xl tracking-[0.4em]`}
              inputMode="numeric" autoComplete="one-time-code" maxLength={8} value={code} aria-label="Code"
              onChange={(e) => setCode(e.target.value.replace(/\D/g, '').slice(0, 8))}
            />
          </Field>
        </Card>
        <div className="grid gap-3 sm:grid-cols-2" role="radiogroup" aria-label="Kiska phone">
          {KINDS.map(([value, title, line, Icon]) => (
            <button key={value} type="button" role="radio" aria-checked={kind === value} onClick={() => setKind(value)}
              className={`flex items-center gap-4 rounded-3xl p-5 text-left ring-2 transition
                ${kind === value ? 'bg-emerald-50 ring-emerald-600' : 'bg-white ring-stone-200'}`}>
              <Icon className="size-8 shrink-0 text-emerald-700" aria-hidden />
              <span>
                <span className="block text-xl font-semibold text-stone-900">{title}</span>
                <span className="block text-stone-500">{line}</span>
              </span>
            </button>
          ))}
        </div>
        <ErrorNote>{error}</ErrorNote>
        <Button type="submit" icon={KeyRound} disabled={busy || code.length !== 8} className="py-4 text-xl">
          {busy ? 'Jod rahe hain...' : 'Phone jodiye'}
        </Button>
      </form>
    </AppShell>
  )
}
