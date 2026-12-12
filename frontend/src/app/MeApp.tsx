// Her own phone (section 11.2): Home (Khata), Hisaab, Reports, More, plus Loan (and Loan maangiye),
// Goals, Schemes, Income, Approvals, Scan to approve, Privacy, Language and voice, and Gram sangathan.
// The single centre mic (BottomBar + SakhiButton) stays in the middle of the bottom bar on every screen.
import { useEffect, useState } from 'react'
import { MeNavContext, type MeTab } from '../components/meNav'
import { Approvals } from '../screens/me/Approvals'
import { Federation } from '../screens/me/Federation'
import { Goals } from '../screens/me/Goals'
import { Hisaab } from '../screens/me/Hisaab'
import { Income } from '../screens/me/Income'
import { Khata, type MeScreen } from '../screens/me/Khata'
import { Disputes } from '../screens/me/Disputes'
import { Learn, WhatsNew } from '../screens/me/Learn'
import { Loan } from '../screens/me/Loan'
import { Messages } from '../screens/me/Messages'
import { PayUpi } from '../screens/me/PayUpi'
import { More } from '../screens/me/More'
import { Privacy } from '../screens/me/Privacy'
import { Reports } from '../screens/me/Reports'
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

function activeTabFor(screen: MeScreen): MeTab {
  if (screen === 'hisaab' || screen === 'income') return 'hisaab'
  if (screen === 'reports') return 'reports'
  if (['more', 'settings', 'privacy', 'schemes', 'approvals', 'scan', 'federation', 'learn', 'whats_new', 'messages'].includes(screen)) return 'more'
  if (screen === 'disputes') return 'hisaab'
  return 'khata'
}

export function MeApp({ me, onManage }: { me: Me; onManage?: () => void }) {
  // Someone who serves only a VO or CLF starts on its screen; everyone else on her khata.
  const start: MeScreen = me.roles.length === 0 && me.federations?.length ? 'federation' : 'khata'
  const [screen, setScreen] = useState<MeScreen>(start)
  const [ask, setAsk] = useState<{ amount: number | null } | null>(null)
  const [pendingApprovals, setPendingApprovals] = useState(0)
  const bus = useSakhiBus()
  const home = () => { setAsk(null); setScreen(start) }

  useEffect(() => {
    takeOpening(ME_PLACES, bus.opening, (o) => {
      switch (o.place) {
        case 'loan_request': setAsk({ amount: o.amount }); setScreen('loan'); break
        case 'khata': case 'call': case 'passbook': {
          setScreen(o.place === 'passbook' ? 'reports' : 'khata')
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

  const onTab = (tab: MeTab) => {
    setAsk(null)
    setScreen(tab)
  }

  let view: React.ReactNode
  switch (screen) {
    case 'hisaab':
      view = <Hisaab me={me} speaker={speaker} listener={listener} onGo={setScreen} />
      break
    case 'reports':
      view = <Reports me={me} speaker={speaker} onGo={setScreen} />
      break
    case 'more':
      view = <More me={me} speaker={speaker} onGo={setScreen} onManage={onManage} />
      break
    case 'loan':
      view = <Loan me={me} speaker={speaker} listener={listener} ask={ask} onBack={home} onPay={() => setScreen('pay')} />
      break
    case 'goals':
      view = <Goals me={me} speaker={speaker} listener={listener} onBack={home} />
      break
    case 'schemes':
      view = <Schemes me={me} speaker={speaker} onBack={() => setScreen('more')} />
      break
    case 'income':
      view = <Income me={me} speaker={speaker} listener={listener} onBack={home} />
      break
    case 'settings':
      view = <Settings me={me} speaker={speaker} listener={listener} onBack={() => setScreen('more')} />
      break
    case 'approvals':
      view = <Approvals me={me} speaker={speaker} onBack={home} />
      break
    case 'scan':
      view = <ScanToApprove me={me} speaker={speaker} onBack={home} />
      break
    case 'pay':
      view = <PayUpi me={me} speaker={speaker} listener={listener} onBack={home} />
      break
    case 'disputes':
      view = <Disputes me={me} speaker={speaker} listener={listener} onBack={() => setScreen('hisaab')} />
      break
    case 'learn':
      view = <Learn me={me} speaker={speaker} onBack={() => setScreen('more')} />
      break
    case 'whats_new':
      view = <WhatsNew me={me} speaker={speaker} onBack={() => setScreen('more')} />
      break
    case 'messages':
      view = <Messages me={me} speaker={speaker} listener={listener} onBack={() => setScreen('more')} />
      break
    case 'privacy':
      view = <Privacy me={me} speaker={speaker} onBack={() => setScreen('more')} />
      break
    case 'federation':
      view = <Federation me={me} speaker={speaker} listener={listener}
        onBack={start === 'federation' ? undefined : () => setScreen('more')} onSign={() => setScreen('approvals')} />
      break
    default:
      view = <Khata me={me} speaker={speaker} onGo={setScreen} onManage={onManage} onPendingCount={setPendingApprovals} />
  }

  return (
    <MeNavContext.Provider value={{ active: activeTabFor(screen), onTab, pendingApprovals }}>
      {view}
    </MeNavContext.Provider>
  )
}
