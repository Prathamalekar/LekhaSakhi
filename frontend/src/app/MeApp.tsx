// Her own phone (section 11.2): Khata first, then Loan, Approvals, Scan to approve and Privacy.
// Pay by UPI, Ask Sakhi and Language and voice come in the next part of A7.
import { useState } from 'react'
import { Approvals } from '../screens/me/Approvals'
import { Khata, type MeScreen } from '../screens/me/Khata'
import { Loan } from '../screens/me/Loan'
import { Privacy } from '../screens/me/Privacy'
import { ScanToApprove } from '../screens/me/ScanToApprove'
import { createSpeaker } from '../store/speech'
import type { Me } from '../store/types'

const speaker = createSpeaker()

export function MeApp({ me, onManage }: { me: Me; onManage?: () => void }) {
  const [screen, setScreen] = useState<MeScreen>('khata')
  const home = () => setScreen('khata')
  switch (screen) {
    case 'loan': return <Loan me={me} speaker={speaker} onBack={home} />
    case 'approvals': return <Approvals me={me} speaker={speaker} onBack={home} />
    case 'scan': return <ScanToApprove me={me} speaker={speaker} onBack={home} />
    case 'privacy': return <Privacy me={me} speaker={speaker} onBack={home} />
    default: return <Khata me={me} speaker={speaker} onGo={setScreen} onManage={onManage} />
  }
}
