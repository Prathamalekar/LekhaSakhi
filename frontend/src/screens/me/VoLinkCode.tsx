// "Samooh jodne ka code" (federation.linking): a VO's people make a one-time 8-digit code and tell it
// to an SHG; the SHG's people manager enters it in its profile, hears the read-back and says "haan".
// The code is shown once, works once, for 48 hours.
import { Link2 } from 'lucide-react'
import { useState } from 'react'
import { Button, Card, ErrorNote } from '../../components/ui'
import * as fed from '../../store/federation'
import type { Id, LinkCode } from '../../store/types'
import { shown } from '../../store/types'
import type { Speaker } from '../../voice/types'
import { t as tt } from '../../i18n'

export function VoLinkCode({ voId, speaker }: { voId: Id; speaker: Speaker }) {
  const [made, setMade] = useState<LinkCode | null>(null)
  const [error, setError] = useState<string | null>(null)

  async function make() {
    setError(null)
    try {
      const r = await fed.makeLinkCode(voId)
      setMade(r)
      speaker.cancel()
      void speaker.speak(r.line)
    } catch (err) {
      setError(shown(err))
    }
  }

  const until = made ? new Date(made.expires_at).toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) : ''
  return (
    <Card className="space-y-2.5">
      <p className="flex items-center gap-2 font-semibold text-ink"><Link2 className="size-5 text-primary" aria-hidden /> {tt('Samooh jodne ka code')}</p>
      {made ? (
        <>
          <p className="text-[2.25rem] font-bold tracking-widest tabular-nums text-primary-deep">{made.code.slice(0, 4)} {made.code.slice(4)}</p>
          <p className="text-[0.9375rem] text-ink-soft">{tt('Samooh ki bookkeeper ya CRP ise “Samooh profile” mein daale. Ek hi baar,')} {until} {tt('tak.')}</p>
        </>
      ) : (
        <p className="text-[0.9375rem] text-ink-soft">{tt('Naya samooh is VO se judna chahe to code banaiye aur use bataiye.')}</p>
      )}
      <Button kind="secondary" className="w-full" onClick={() => void make()}>{made ? tt('Ek aur code') : tt('Code banaiye')}</Button>
      <ErrorNote>{error}</ErrorNote>
    </Card>
  )
}
