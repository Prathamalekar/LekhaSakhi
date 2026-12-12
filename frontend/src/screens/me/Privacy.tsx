// Her privacy (section 11.2): what her information is kept for, purpose by purpose, and taking any
// one back. Her "haan" to give one is asked in an open meeting (or by the CRP); here she only sees
// and withdraws.
import { ShieldOff } from 'lucide-react'
import { useEffect, useState } from 'react'
import { PhoneFrame } from '../../components/PhoneFrame'
import { Badge, Button, ErrorNote } from '../../components/ui'
import * as mine from '../../store/me'
import type { Consents, Me } from '../../store/types'
import { shown } from '../../store/types'
import { say } from '../../voice/readback'
import type { Speaker } from '../../voice/types'

const PURPOSES = ['keep_records', 'voice_transcripts', 'voice_match', 'whatsapp_receipts', 'income_for_loans',
  'share_with_federation', 'share_with_lokos', 'aadhaar_check']

export function Privacy({ me, speaker, onBack }: { me: Me; speaker: Speaker; onBack: () => void }) {
  const [consents, setConsents] = useState<Consents | null>(null)
  const [asking, setAsking] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let alive = true
    if (me.member_id) mine.myConsents(me.member_id).then((c) => { if (alive) setConsents(c) }, (err) => { if (alive) setError(shown(err)) })
    return () => { alive = false }
  }, [me.member_id])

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
    <PhoneFrame title="Meri jaankaari" who={me.name} online={consents ? true : null} speaker={speaker} help={say('me_help_privacy')} onBack={onBack}>
      <p className="rounded-2xl bg-white p-4 ring-1 ring-stone-200">{say('me_help_privacy').show}</p>
      {consents && (
        <ul className="space-y-3">
          {PURPOSES.map((purpose) => {
            const line = say(`consent_purpose_${purpose}`)
            const given = consents.given.includes(purpose)
            return (
              <li key={purpose} className="space-y-2 rounded-2xl bg-white p-4 shadow-sm ring-1 ring-stone-200">
                <button type="button" className="w-full text-left" onClick={() => { speaker.cancel(); void speaker.speak(line) }}>{line.show}</button>
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone={given ? 'green' : 'stone'}>{given ? 'Sahmati di hai' : 'Sahmati nahi'}</Badge>
                  {given && asking !== purpose && (
                    <Button kind="ghost" icon={ShieldOff} onClick={() => setAsking(purpose)}>Wapas lijiye</Button>
                  )}
                  {given && asking === purpose && (
                    <>
                      <Button kind="no" icon={ShieldOff} onClick={() => void withdraw(purpose)}>Haan, wapas lijiye</Button>
                      <Button kind="ghost" onClick={() => setAsking(null)}>Rehne dijiye</Button>
                    </>
                  )}
                </div>
              </li>
            )
          })}
        </ul>
      )}
      <ErrorNote>{error}</ErrorNote>
    </PhoneFrame>
  )
}
