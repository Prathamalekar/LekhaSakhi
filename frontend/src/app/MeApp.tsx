// Her own phone (section 11.2): Khata first, with her voice home on top (she says what she wants and
// it opens), then Loan (and Loan maangiye), Approvals, Scan to approve and Privacy.
// Pay by UPI, Ask Sakhi and Language and voice come in the next part of A7.
import { useState } from 'react'
import { Approvals } from '../screens/me/Approvals'
import { Khata, type MeScreen } from '../screens/me/Khata'
import { Loan } from '../screens/me/Loan'
import { Privacy } from '../screens/me/Privacy'
import { ScanToApprove } from '../screens/me/ScanToApprove'
import { createPhoneListener, createSpeaker } from '../store/speech'
import type { Me } from '../store/types'
import { createBrowserListener } from '../voice/browserListener'

const speaker = createSpeaker()
// Android's own recognizer on the phone; the browser's, where it has one, for testing on a computer.
const listener = createPhoneListener() ?? createBrowserListener('hi-IN')

export function MeApp({ me, onManage }: { me: Me; onManage?: () => void }) {
  const [screen, setScreen] = useState<MeScreen>('khata')
  const [ask, setAsk] = useState<{ amount: number | null } | null>(null)
  const home = () => { setAsk(null); setScreen('khata') }
  switch (screen) {
    case 'loan': return <Loan me={me} speaker={speaker} listener={listener} ask={ask} onBack={home} />
    case 'approvals': return <Approvals me={me} speaker={speaker} onBack={home} />
    case 'scan': return <ScanToApprove me={me} speaker={speaker} onBack={home} />
    case 'privacy': return <Privacy me={me} speaker={speaker} onBack={home} />
    default: return <Khata me={me} speaker={speaker} listener={listener} onGo={setScreen}
      onAsk={(amount) => { setAsk({ amount }); setScreen('loan') }} onManage={onManage} />
  }
}
