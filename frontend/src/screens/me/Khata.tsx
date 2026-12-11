// Her khata (section 11.2): savings by type, her loan, and what she owes, each number spoken when
// she taps it and only to her. With no network, the last answer this phone had, marked so.
import { BookOpen, CircleCheck, HandCoins, PhoneCall, QrCode, ShieldCheck, UsersRound } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { PhoneFrame } from '../../components/PhoneFrame'
import { ErrorNote, rupees } from '../../components/ui'
import { khataFigures } from '../../flow/myBooks'
import * as approvals from '../../store/approvals'
import * as mine from '../../store/me'
import * as reports from '../../store/reports'
import { canScanQr } from '../../store/offlineApproval'
import type { Involved, Me, Position } from '../../store/types'
import { shown } from '../../store/types'
import type { Place } from '../../flow/route'
import type { Decision } from '../../store/route'
import { say } from '../../voice/readback'
import type { Listener, Speaker } from '../../voice/types'
import { SpeakToGo } from './SpeakToGo'

export type MeScreen = 'khata' | 'loan' | 'approvals' | 'scan' | 'privacy'

export function Khata({ me, speaker, listener, onGo, onAsk, onManage }: {
  me: Me
  speaker: Speaker
  listener: Listener | null
  onGo: (to: MeScreen) => void
  onAsk: (amount: number | null) => void   // her voice home asked for a loan: the request, amount filled
  onManage?: () => void      // the CRP, bookkeeper and office bearers: the group's screens
}) {
  const [position, setPosition] = useState<Position | null>(null)
  const [stale, setStale] = useState(false)
  const [asked, setAsked] = useState<Involved[]>([])
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let alive = true
    if (me.member_id) {
      mine.khata(me.member_id).then((k) => { if (alive) { setPosition(k.value); setStale(k.stale) } },
        (err) => { if (alive) { setError(shown(err)); setStale(true) } })
    }
    approvals.mine().then((list) => { if (alive) setAsked(list) }, () => { if (alive) setAsked([]) })
    return () => { alive = false }
  }, [me.member_id])

  async function sayTotal(kind: 'savings' | 'loan') {
    if (!me.member_id) return
    speaker.cancel()
    try {
      void speaker.speak((await mine.sayBalance(me.member_id, kind)).line)
    } catch (err) {
      setError(shown(err))
    }
  }

  const [calling, setCalling] = useState(false)

  /** Her phone rings with her balance: for when reading the screen is hard. */
  async function callMe() {
    if (!me.member_id) return
    setCalling(true)
    setError(null)
    try {
      void speaker.speak((await mine.callMe(me.member_id)).line)
    } catch (err) {
      setError(shown(err))
    } finally {
      setCalling(false)
    }
  }

  const [reading, setReading] = useState(false)

  /** Her passbook: the summary said aloud, then the PDF in the phone's viewer. */
  async function openPassbook() {
    if (!me.member_id) return
    setReading(true)
    setError(null)
    speaker.cancel()
    try {
      void speaker.speak((await reports.passbook(me.member_id)).line)
      await reports.keepFile(await reports.passbookPdf(me.member_id), 'passbook.pdf')
    } catch (err) {
      setError(shown(err))
    } finally {
      setReading(false)
    }
  }

  const mic = useRef<HTMLButtonElement>(null)

  // The places her voice home may open: what this phone and her role allow.
  const places: Place[] = ['khata', 'loan', 'approvals', 'privacy', 'help',
    ...(me.member_id ? ['loan_request', 'call', 'passbook'] as const : []),
    ...(canScanQr() ? ['scan'] as const : []), ...(onManage ? ['group'] as const : [])]

  function open(decision: Decision) {
    switch (decision.place) {
      case 'khata': void sayTotal('savings'); break
      case 'loan_request': onAsk(decision.amount); break
      case 'call': void callMe(); break
      case 'passbook': void openPassbook(); break
      case 'group': onManage?.(); break
      case 'loan': case 'approvals': case 'scan': case 'privacy': onGo(decision.place); break
      default: break        // help: the line was said
    }
  }

  const toSign = asked.filter((a) => a.as === 'signer' || (a.as === 'member' && a.proposal.needs_consent && !a.proposal.consented))
  const action = toSign.length
    ? { label: `Manzoori dijiye (${toSign.length})`, icon: CircleCheck, onClick: () => onGo('approvals') }
    : canScanQr() ? { label: 'QR se manzoori', icon: QrCode, onClick: () => onGo('scan') } : undefined

  return (
    <PhoneFrame title="Mera khata" who={me.name} online={position ? !stale : null} speaker={speaker}
      help={say('me_help_khata')} action={action} onMic={listener ? () => mic.current?.click() : undefined}>
      <SpeakToGo speaker={speaker} listener={listener} places={places} onPlace={open} micRef={mic} />
      {stale && position && <p className="rounded-2xl bg-amber-50 p-3 text-amber-900">{say('me_offline').show}</p>}
      {position && (
        <div className="grid grid-cols-2 gap-3">
          <button type="button" onClick={() => void sayTotal('savings')} className="min-h-28 rounded-2xl bg-white p-4 text-left shadow-sm ring-1 ring-stone-200">
            <p className="text-stone-500">Kul bachat</p>
            <p className="text-4xl font-bold tabular-nums text-emerald-800">{rupees(position.savings_total)}</p>
          </button>
          <button type="button" onClick={() => void sayTotal('loan')} className="min-h-28 rounded-2xl bg-white p-4 text-left shadow-sm ring-1 ring-stone-200">
            <p className="text-stone-500">Baaki loan</p>
            <p className="text-4xl font-bold tabular-nums text-stone-900">{rupees(position.loan)}</p>
          </button>
        </div>
      )}
      {position && (
        <ul className="divide-y divide-stone-100 rounded-2xl bg-white shadow-sm ring-1 ring-stone-200">
          {khataFigures(position).map((f) => (
            <li key={f.key}>
              <button type="button" onClick={() => { speaker.cancel(); void speaker.speak(f.line) }}
                className="flex min-h-14 w-full items-center justify-between gap-3 px-4 py-3 text-left">
                <span>{f.label}</span>
                <span className="text-2xl font-bold tabular-nums">{rupees(f.amount)}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      <div className="grid grid-cols-2 gap-3">
        <button type="button" onClick={() => onGo('loan')} className="flex min-h-16 items-center gap-3 rounded-2xl bg-white px-4 shadow-sm ring-1 ring-stone-200">
          <HandCoins className="size-7 text-emerald-700" aria-hidden /> Mera loan
        </button>
        <button type="button" onClick={() => onGo('approvals')} className="flex min-h-16 items-center gap-3 rounded-2xl bg-white px-4 shadow-sm ring-1 ring-stone-200">
          <CircleCheck className="size-7 text-emerald-700" aria-hidden /> Manzoori
        </button>
        {me.member_id && (
          <button type="button" disabled={calling} onClick={() => void callMe()} className="flex min-h-16 items-center gap-3 rounded-2xl bg-white px-4 shadow-sm ring-1 ring-stone-200 disabled:opacity-60">
            <PhoneCall className="size-7 text-emerald-700" aria-hidden /> {calling ? 'Call lag rahi hai…' : 'Call karke bataiye'}
          </button>
        )}
        {me.member_id && (
          <button type="button" disabled={reading} onClick={() => void openPassbook()} className="flex min-h-16 items-center gap-3 rounded-2xl bg-white px-4 shadow-sm ring-1 ring-stone-200 disabled:opacity-60">
            <BookOpen className="size-7 text-emerald-700" aria-hidden /> {reading ? 'Ban rahi hai…' : 'Paasbook'}
          </button>
        )}
        <button type="button" onClick={() => onGo('privacy')} className="flex min-h-16 items-center gap-3 rounded-2xl bg-white px-4 shadow-sm ring-1 ring-stone-200">
          <ShieldCheck className="size-7 text-emerald-700" aria-hidden /> Meri jaankaari
        </button>
        {onManage && (
          <button type="button" onClick={onManage} className="flex min-h-16 items-center gap-3 rounded-2xl bg-white px-4 shadow-sm ring-1 ring-stone-200">
            <UsersRound className="size-7 text-emerald-700" aria-hidden /> Samooh sambhaliye
          </button>
        )}
        {canScanQr() && (
          <button type="button" onClick={() => onGo('scan')} className="flex min-h-16 items-center gap-3 rounded-2xl bg-white px-4 shadow-sm ring-1 ring-stone-200">
            <QrCode className="size-7 text-emerald-700" aria-hidden /> QR se manzoori
          </button>
        )}
      </div>
      <ErrorNote>{error}</ErrorNote>
    </PhoneFrame>
  )
}
