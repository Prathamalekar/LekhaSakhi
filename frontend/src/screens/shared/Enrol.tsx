// Shared Enrol (section 5): one clear task per step, big steps, plain reason for device binding.
import { KeyRound, Smartphone, Users } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { AppShell, PageTitle } from '../../components/AppShell'
import { Button, Card, ErrorNote, Field, inputClass } from '../../components/ui'
import { APP_VERSION, enrolThisBrowser } from '../../store/device'
import * as session from '../../store/session'
import { shown } from '../../store/types'
import { t as tt } from '../../i18n'

type Kind = 'personal' | 'group_phone'

const KINDS: Array<[Kind, string, string, typeof Smartphone]> = [
  ['personal', 'Mera apna phone', 'Sirf aapka khata, aur aapke hastakshar', Smartphone],
  ['group_phone', 'Samooh ka phone', 'Baithak isi phone par chalegi', Users],
]

/** `browser`: a laptop's browser, bound to her own account only (a VO's office bearers, say). */
export function Enrol({ onDone, browser = false }: { onDone: () => void; browser?: boolean }) {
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
      if (browser) await enrolThisBrowser(code)
      else await session.enrol(code, kind, APP_VERSION)
      await session.signIn()
      onDone()
    } catch (err) {
      setError(shown(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <AppShell micDisabled>
      <div className="mx-auto w-full max-w-xl space-y-5">
        <PageTitle
          title={tt(browser ? 'Yeh browser jodiye' : 'Phone jodiye')}
          subtitle={tt('CRP ya padadhikari se mila 8 ankon ka code daaliye.')}
        />

        <form onSubmit={(e) => void submit(e)} className="flex flex-col gap-5">
          <Card className="space-y-4">
            <p className="inline-flex items-center gap-2 text-[0.875rem] font-semibold uppercase tracking-wide text-primary">
              {tt('Kadam 1 · 8 ankon ka code')}
            </p>
            <Field label={tt('Code')} hint={tt('Code 15 minute tak, ek hi baar chalta hai.')}>
              <input
                className={`${inputClass} text-center font-mono text-[2rem] font-bold tracking-[0.3em] tabular-nums`}
                inputMode="numeric"
                autoComplete="one-time-code"
                maxLength={8}
                value={code}
                aria-label={tt('Code')}
                placeholder="00000000"
                onChange={(e) => setCode(e.target.value.replace(/\D/g, '').slice(0, 8))}
              />
            </Field>
          </Card>

          {browser ? (
            <Card>
              <p className="text-[0.875rem] text-ink-soft">
                {tt('Is browser par ek key banegi taaki aapke hastakshar isi browser se pakke hon. Yahan sirf aapka apna khata aur aapke kaam khulte hain.')}
              </p>
            </Card>
          ) : (
          <Card className="space-y-3">
            <p className="text-[0.875rem] font-semibold uppercase tracking-wide text-primary">
              {tt('Kadam 2 · Yeh kiska phone hai?')}
            </p>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2" role="radiogroup" aria-label={tt('Kiska phone')}>
              {KINDS.map(([value, title, line, Icon]) => {
                const selected = kind === value
                return (
                  <button
                    key={value}
                    type="button"
                    role="radio"
                    aria-checked={selected}
                    onClick={() => setKind(value)}
                    className={`flex min-h-[5rem] items-center gap-3.5 rounded-2xl border-2 p-4 text-left transition ${
                      selected
                        ? 'border-primary bg-sage/55'
                        : 'border-line bg-ivory hover:border-primary/40'
                    }`}
                  >
                    <span className={`flex size-11 shrink-0 items-center justify-center rounded-xl ${selected ? 'bg-primary text-surface' : 'bg-surface text-primary'}`}>
                      <Icon className="size-6" aria-hidden />
                    </span>
                    <span className="min-w-0">
                      <span className="block text-[1.0625rem] font-semibold text-ink">{tt(title)}</span>
                      <span className="block text-[0.875rem] text-ink-soft">{line}</span>
                    </span>
                  </button>
                )
              })}
            </div>
            <p className="text-[0.875rem] text-ink-soft">
              {tt('Is phone par ek key banegi taaki aapki entries aur hastakshar aap hi ke phone se pakke hon. Mic aur camera ki ijaazat tabhi maangi jaayegi jab aap bolengi ya QR scan karengi.')}
            </p>
          </Card>
          )}

          <ErrorNote>{error}</ErrorNote>

          <Button type="submit" icon={KeyRound} disabled={busy || code.length !== 8} className="min-h-[3.5rem] text-[1.125rem]">
            {busy ? tt('Jod rahe hain…') : tt(browser ? 'Yeh browser jodiye' : 'Phone jodiye')}
          </Button>
        </form>
      </div>
    </AppShell>
  )
}
