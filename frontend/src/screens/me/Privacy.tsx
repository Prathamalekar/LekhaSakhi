// Her privacy (section 5, section 7 & section 11.2): what her information is kept for,
// purpose by purpose, and taking any one back. Reachable in two taps from Home.
import { ShieldCheck, ShieldOff, Volume2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { PhoneFrame } from '../../components/PhoneFrame'
import { ErrorState, LoadingState } from '../../components/States'
import { Badge, Button, Card, ErrorNote } from '../../components/ui'
import * as mine from '../../store/me'
import type { Consents, Me } from '../../store/types'
import { shown } from '../../store/types'
import { say } from '../../voice/readback'
import type { Speaker } from '../../voice/types'
import { t as tt } from '../../i18n'

const PURPOSES = [
  'keep_records',
  'voice_transcripts',
  'voice_match',
  'whatsapp_receipts',
  'income_for_loans',
  'share_with_federation',
  'share_with_lokos',
  'aadhaar_check',
]

export function Privacy({ me, speaker, onBack }: { me: Me; speaker: Speaker; onBack: () => void }) {
  const [consents, setConsents] = useState<Consents | null>(null)
  const [loading, setLoading] = useState(Boolean(me.member_id))
  const [asking, setAsking] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [reloadKey, setReloadKey] = useState(0)

  useEffect(() => {
    let alive = true
    if (me.member_id) {
      mine.myConsents(me.member_id).then(
        (c) => { if (alive) { setConsents(c); setLoading(false) } },
        (err) => { if (alive) { setError(shown(err)); setLoading(false) } },
      )
    }
    return () => { alive = false }
  }, [me.member_id, reloadKey])

  async function withdraw(purpose: string) {
    if (!me.member_id) return
    setError(null)
    try {
      setConsents(await mine.withdrawConsent(me.member_id, purpose, 'हाँ'))
      setAsking(null)
    } catch (err) {
      setError(shown(err))
    }
  }

  return (
    <PhoneFrame
      title={tt('Meri jaankaari')}
      who={me.name}
      online={consents ? true : null}
      speaker={speaker}
      help={say('me_help_privacy')}
      onBack={onBack}
    >
      <Card className="flex items-start gap-3 bg-sage/45 border-primary/25">
        <ShieldCheck className="mt-0.5 size-6 shrink-0 text-primary" aria-hidden />
        <p className="text-[1rem] text-ink">{say('me_help_privacy').show}</p>
      </Card>

      {loading && <LoadingState label={tt('Aapki sahmati load ho rahi hai…')} />}
      {!loading && error && !consents && (
        <ErrorState
          message={error}
          onRetry={() => { setError(null); setLoading(true); setReloadKey((k) => k + 1) }}
        />
      )}

      {consents && (
        <ul className="space-y-3">
          {PURPOSES.map((purpose) => {
            const line = say(`consent_purpose_${purpose}`)
            const given = consents.given.includes(purpose)
            return (
              <li key={purpose}>
                <Card className="space-y-3">
                  <button
                    type="button"
                    aria-label={line.speak}
                    className="flex w-full items-start justify-between gap-3 text-left transition hover:text-primary"
                    onClick={() => { speaker.cancel(); void speaker.speak(line) }}
                  >
                    <span className="text-[1rem] font-medium text-ink">{line.show}</span>
                    <Volume2 className="mt-0.5 size-5 shrink-0 text-primary" aria-hidden />
                  </button>
                  <div className="flex flex-wrap items-center gap-2.5">
                    <Badge tone={given ? 'green' : 'stone'}>
                      {given ? tt('Sahmati di hai') : tt('Sahmati nahi')}
                    </Badge>
                    {given && asking !== purpose && (
                      <Button kind="ghost" icon={ShieldOff} onClick={() => setAsking(purpose)}>
                        {tt('Wapas lijiye')}
                      </Button>
                    )}
                    {given && asking === purpose && (
                      <div className="flex w-full flex-wrap gap-2 pt-1">
                        <Button kind="no" icon={ShieldOff} onClick={() => void withdraw(purpose)}>
                          {tt('Haan, wapas lijiye')}
                        </Button>
                        <Button kind="secondary" onClick={() => setAsking(null)}>
                          {tt('Rehne dijiye')}
                        </Button>
                      </div>
                    )}
                  </div>
                </Card>
              </li>
            )
          })}
        </ul>
      )}

      {consents && <ErrorNote>{error}</ErrorNote>}
    </PhoneFrame>
  )
}
