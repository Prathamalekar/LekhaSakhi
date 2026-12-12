// Her own phone (section 11.2): Khata first, then Loan (and Loan maangiye), Goals, Schemes, Income,
// Approvals, Scan to approve, Privacy, Language and voice, and her VO's or CLF's view (Gram sangathan). The Sakhi button (App) sits on every
// screen: when she says "… kholo", the place comes through voice/sakhiBus and opens here.
import { useEffect, useState } from 'react'
import { Approvals } from '../screens/me/Approvals'
import { Federation } from '../screens/me/Federation'
import { Goals } from '../screens/me/Goals'
import { Income } from '../screens/me/Income'
import { Khata, type MeScreen } from '../screens/me/Khata'
import { Loan } from '../screens/me/Loan'
import { Privacy } from '../screens/me/Privacy'
import { ScanToApprove } from '../screens/me/ScanToApprove'
import { Schemes } from '../screens/me/Schemes'
import { Settings } from '../screens/me/Settings'
import * as mine from '../store/me'
import * as reports from '../store/reports'
import { ApiError, type Line, type Me } from '../store/types'
import { takeOpening, useSakhiBus } from '../voice/sakhiBus'
import { ME_PLACES } from './places'
import { listener, speaker } from './voices'

/** Say a line from the server, or what went wrong. */
function sayFrom(work: Promise<{ line: Line }>): void {
  speaker.cancel()
  work.then((r) => speaker.speak(r.line), (err) => {
    if (err instanceof ApiError) void speaker.speak({ speak: err.speak ?? '', show: err.show })
  })
}

export function MeApp({ me, onManage }: { me: Me; onManage?: () => void }) {
  // Someone who serves only a VO or CLF starts on its screen; everyone else on her khata.
  const start: MeScreen = me.roles.length === 0 && me.federations?.length ? 'federation' : 'khata'
  const [screen, setScreen] = useState<MeScreen>(start)
  const [ask, setAsk] = useState<{ amount: number | null } | null>(null)
  const bus = useSakhiBus()
  const home = () => { setAsk(null); setScreen(start) }

  useEffect(() => {
    takeOpening(ME_PLACES, bus.opening, (o) => {
      switch (o.place) {
        case 'loan_request': setAsk({ amount: o.amount }); setScreen('loan'); break
        case 'khata': case 'call': case 'passbook': {
          setScreen('khata')
          const id = me.member_id
          if (!id) break
          if (o.place === 'khata') sayFrom(mine.sayBalance(id, 'savings'))
          else if (o.place === 'call') sayFrom(mine.callMe(id))
          else sayFrom(reports.passbook(id).then(async (r) => { await reports.keepFile(await reports.passbookPdf(id), 'passbook.pdf'); return r }))
          break
        }
        case 'help': break
        default: setAsk(null); setScreen(o.place as MeScreen)
      }
    })
  }, [bus.opening, me.member_id])

  switch (screen) {
    case 'loan': return <Loan me={me} speaker={speaker} listener={listener} ask={ask} onBack={home} />
    case 'goals': return <Goals me={me} speaker={speaker} listener={listener} onBack={home} />
    case 'schemes': return <Schemes me={me} speaker={speaker} onBack={home} />
    case 'income': return <Income me={me} speaker={speaker} listener={listener} onBack={home} />
    case 'settings': return <Settings me={me} speaker={speaker} onBack={home} />
    case 'approvals': return <Approvals me={me} speaker={speaker} onBack={home} />
    case 'scan': return <ScanToApprove me={me} speaker={speaker} onBack={home} />
    case 'privacy': return <Privacy me={me} speaker={speaker} onBack={home} />
    case 'federation': return <Federation me={me} speaker={speaker} listener={listener}
      onBack={start === 'federation' ? undefined : home} onSign={() => setScreen('approvals')} />
    default: return <Khata me={me} speaker={speaker} onGo={setScreen} onManage={onManage} />
  }
}
