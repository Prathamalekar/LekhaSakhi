// "QR se data" (store/transfer.ts): where there is no network, the meeting phone hands the meeting
// to the admin's screen by QR. The admin's screen shows its one-time key; the phone scans it and
// shows the meeting, encrypted for that screen, frame after frame; the admin's camera collects
// them. She keeps the CSV at once, and once online carries the meeting to the server, which checks
// every event against the meeting phone's own key.
import { CheckCircle2, Download, QrCode, ScanLine, Send, Smartphone, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { AppShell, PageTitle, type NavTarget } from '../../components/AppShell'
import { QrCamera } from '../../components/QrCamera'
import { QrFrames } from '../../components/QrFrames'
import { Badge, Button, Card, ErrorNote } from '../../components/ui'
import { transferTotals } from '../../flow/transferCsv'
import * as transfer from '../../store/transfer'
import type { Carried, Receiver, Transfer } from '../../store/transfer'
import type { Group } from '../../store/types'
import { shown } from '../../store/types'

const rupees = (n: number) => `₹${n.toLocaleString('en-IN')}`

function SendCard() {
  const [parts, setParts] = useState<string[][] | null>(null)
  const [at, setAt] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function begin() {
    setBusy(true)
    setError(null)
    try {
      setParts(await transfer.framesForAdmin())
      setAt(0)
    } catch (err) {
      if (!(err instanceof transfer.ScanCancelled)) setError(shown(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card className="space-y-3">
      <h2 className="flex items-center gap-2 text-[1.125rem] font-semibold text-ink"><Smartphone className="size-5" />Is phone se bhejiye</h2>
      {!parts ? (
        <>
          <p className="text-[0.9375rem] text-ink-soft">
            Admin apni screen par "Data lijiye" kholein. Phir yahan dabaiye aur unki screen ka QR scan kijiye.
            Baithak ka hisaab sirf unki screen khol paayegi.
          </p>
          <Button icon={ScanLine} disabled={busy} onClick={() => void begin()}>Admin ki screen ka QR scan kijiye</Button>
        </>
      ) : (
        <>
          <p className="text-[0.9375rem] text-ink-soft">
            Phone ko admin ke camera ke saamne sthir rakhiye. QR badalte rahenge; unki screen par sab mil jaane tak rukiye.
          </p>
          {parts.length > 1 && <Badge tone="amber">Hissa {at + 1} / {parts.length}</Badge>}
          <QrFrames key={at} frames={parts[at]} label="Baithak ka data, QR mein" intervalMs={450} />
          <div className="flex flex-wrap gap-2">
            {at + 1 < parts.length && <Button icon={Send} onClick={() => setAt(at + 1)}>Agla hissa</Button>}
            <Button kind="secondary" icon={X} onClick={() => { setParts(null); setAt(0) }}>Band kijiye</Button>
          </div>
        </>
      )}
      {error && <ErrorNote>{error}</ErrorNote>}
    </Card>
  )
}

type Step = 'idle' | 'key' | 'scan' | 'done'

function ReceiveCard({ group }: { group: Group }) {
  const [step, setStep] = useState<Step>('idle')
  const [rx, setRx] = useState<Receiver | null>(null)
  const [parts, setParts] = useState<Transfer[]>([])
  const [progress, setProgress] = useState<{ have: number; need: number }>({ have: 0, need: 0 })
  const [problems, setProblems] = useState<string[]>([])
  const [carried, setCarried] = useState<Carried | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const frames = useRef(transfer.frameCollector())
  const opening = useRef(false)
  const got = useRef<Transfer[]>([])

  const joined = transfer.joinParts(parts)
  const expected = parts[0]?.parts ?? 0
  const totals = joined ? transferTotals(joined.events) : null

  useEffect(() => {
    const all = transfer.joinParts(parts)
    if (step !== 'done' || !all) return
    void transfer.checkTransfer(all).then(setProblems)
  }, [step, parts])

  async function begin() {
    setError(null)
    got.current = []
    setParts([])
    setProblems([])
    setCarried(null)
    setRx(await transfer.receiver())
    setStep('key')
  }

  function gotPart(part: Transfer) {
    const next = [...got.current.filter((p) => p.part !== part.part || p.device_id !== part.device_id), part]
    got.current = next
    setParts(next)
    setStep(next.length >= part.parts ? 'done' : 'scan')
    frames.current = transfer.frameCollector()
    setProgress({ have: 0, need: 0 })
  }

  async function scanNatively() {
    if (!rx) return
    setError(null)
    try {
      gotPart(await transfer.scanPartNatively(rx))
    } catch (err) {
      if (!(err instanceof transfer.ScanCancelled)) setError(shown(err))
    }
  }

  function onText(text: string) {
    const f = frames.current
    if (f.add(text) === 'new') setProgress({ have: f.have, need: f.need })
    if (!f.complete || opening.current || !rx) return
    opening.current = true
    void f.payload()
      .then((payload) => transfer.openPart(rx, payload))
      .then(gotPart)
      .catch((err) => { setError(shown(err)); frames.current = transfer.frameCollector() })
      .finally(() => { opening.current = false })
  }

  async function keep() {
    if (!joined) return
    setError(null)
    try {
      await transfer.keepCsv(joined)
    } catch (err) {
      setError(shown(err))
    }
  }

  async function send() {
    if (!joined) return
    setBusy(true)
    setError(null)
    try {
      setCarried(await transfer.carry(joined, group.id))
    } catch (err) {
      setError(`${shown(err)} Internet aane par "Server tak bhejiye" phir dabaiye; CSV abhi bhi rakh sakte hain.`)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card className="space-y-3">
      <h2 className="flex items-center gap-2 text-[1.125rem] font-semibold text-ink"><QrCode className="size-5" />Data lijiye (admin)</h2>

      {step === 'idle' && (
        <>
          <p className="text-[0.9375rem] text-ink-soft">
            Jahan internet nahi, wahan meeting phone ka hisaab QR se yahan aata hai. Pehle yeh screen ek QR dikhayegi,
            jo meeting phone scan karega.
          </p>
          <Button icon={QrCode} onClick={() => void begin()}>QR scan kijiye</Button>
        </>
      )}

      {step === 'key' && rx && (
        <>
          <p className="text-[0.9375rem] text-ink-soft">
            1. Meeting phone par "Admin ki screen ka QR scan kijiye" dabaiye aur yeh QR scan karwaiye.
          </p>
          <QrFrames frames={rx.keyFrames} label="Is screen ki chaabi, QR mein" />
          <Button icon={ScanLine} onClick={() => setStep('scan')}>2. Phone QR dikha raha hai: ab scan kijiye</Button>
        </>
      )}

      {step === 'scan' && rx && (
        <>
          {expected > 1 && <Badge tone="amber">Hissa {parts.length + 1} / {expected}: phone par "Agla hissa" dabaiye</Badge>}
          {transfer.scansNatively() ? (
            <Button icon={ScanLine} onClick={() => void scanNatively()}>Camera kholiye</Button>
          ) : (
            <>
              <QrCamera onText={onText} label="Meeting phone ka QR" />
              <p className="text-center text-[0.9375rem] tabular-nums text-ink-soft">
                {progress.need > 0 ? `${progress.have} / ${progress.need} QR mile` : 'Phone ka QR camera ke saamne laiye'}
              </p>
            </>
          )}
          <Button kind="secondary" icon={X} onClick={() => setStep(parts.length ? 'done' : 'key')}>Wapas</Button>
        </>
      )}

      {step === 'done' && joined && totals && (
        <>
          <p className="flex items-center gap-2 font-semibold text-ink"><CheckCircle2 className="size-5 text-primary" />Data mil gaya</p>
          <ul className="space-y-1 text-[0.9375rem] text-ink">
            <li>{joined.events.length} entry, {totals.turns} baari ({totals.confirmed} par "haan")</li>
            <li>"Haan" wali rakam: {rupees(totals.rupees)}</li>
            {totals.said > 0 && <li>{totals.said} baatcheet ki line</li>}
          </ul>
          {problems.length === 0
            ? <Badge tone="green">Har entry jaanchi: koi badlaav nahi</Badge>
            : <ErrorNote>Kuch entry badli hui lagti hain ({problems.slice(0, 3).join(', ')}). Server inhe nahi lega.</ErrorNote>}
          <p className="text-[0.9375rem] text-ink-soft">
            Rakam meeting phone ki hai. Server har entry ko us phone ki chaabi se jaanchega; tab tak yeh "jaanch baaki" hai.
          </p>
          <div className="flex flex-wrap gap-2">
            <Button icon={Download} onClick={() => void keep()}>CSV download kijiye</Button>
            <Button kind="secondary" icon={Send} disabled={busy || problems.length > 0} onClick={() => void send()}>Server tak bhejiye</Button>
            <Button kind="ghost" icon={X} onClick={() => setStep('idle')}>Nayi shuruaat</Button>
          </div>
          {carried && (
            carried.refused === 0
              ? <Badge tone="green">Server ne liya: {carried.accepted} nayi, {carried.duplicate} pehle se thi</Badge>
              : <ErrorNote>Server ne {carried.accepted} li, {carried.refused} nahi li: {carried.firstRefusal}</ErrorNote>
          )}
        </>
      )}

      {error && <ErrorNote>{error}</ErrorNote>}
    </Card>
  )
}

export function QrTransfer({ group, onNav, onDone }: { group: Group; onNav: (target: NavTarget) => void; onDone: () => void }) {
  return (
    <AppShell groupName={group.name} active="settings" onNav={onNav} wide>
      <PageTitle title="QR se data" subtitle="Bina internet: meeting phone ka hisaab admin ki screen tak, QR se"
        actions={<Button kind="ghost" icon={X} onClick={onDone}>Band</Button>} />
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {transfer.canSendByQr() && <SendCard />}
        <ReceiveCard group={group} />
      </div>
    </AppShell>
  )
}
