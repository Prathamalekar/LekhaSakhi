// "Sandesh" (notify): how her receipts and reminders come to her phone. The choices themselves are
// screens/shared/MessageChoices; a member's mobile number and her "haan" to WhatsApp are recorded by
// the group's people manager (console, Sadasya).
import { MessageCircle } from 'lucide-react'
import { PhoneFrame } from '../../components/PhoneFrame'
import { EmptyState } from '../../components/States'
import { Card } from '../../components/ui'
import type { Me } from '../../store/types'
import { say } from '../../voice/readback'
import type { Listener, Speaker } from '../../voice/types'
import { MessageChoices } from '../shared/MessageChoices'
import { t as tt } from '../../i18n'

export function Messages({ me, speaker, listener, onBack }: {
  me: Me
  speaker: Speaker
  listener: Listener | null
  onBack: () => void
}) {
  return (
    <PhoneFrame title={tt('Sandesh')} who={me.name} online={null} speaker={speaker} help={say('me_help_settings')}
      sayOnOpen={false} onBack={onBack}>
      {me.member_id ? (
        <>
          <MessageChoices memberId={me.member_id} speaker={speaker} listener={listener} />
          <Card className="text-[0.9375rem] text-ink-soft">
            {tt('Raseed har “haan” ke baad aati hai, aur baithak ya kisht se ek din pehle yaad. WhatsApp ke liye mobile number aur aapki “haan” samooh ki bookkeeper Sadasya mein likhti hai.')}
          </Card>
        </>
      ) : (
        <EmptyState icon={MessageCircle} title={tt('Aap samooh ki sadasya nahi hain')}
          message="Sandesh samooh ki sadasya ke apne phone par aate hain." />
      )}
    </PhoneFrame>
  )
}
