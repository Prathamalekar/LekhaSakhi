import { StatusBanner } from '../components/StatusBanner'
import { Button } from '../components/ui'

/** The first tap unlocks audio and asks for the mic, with one line saying why. */
export function Home({ groupName, problems, busy, error, onStart, onReset, onSettings }: {
  groupName: string
  problems: string[]
  busy: boolean
  error: string | null
  onStart: () => void
  onReset: () => void
  onSettings: () => void
}) {
  return (
    <div className="mx-auto flex min-h-screen max-w-xl flex-col justify-center gap-6 p-6">
      <header>
        <p className="text-lg text-emerald-800">LekhaSakhi · Bolti Bahi</p>
        <h1 className="text-4xl font-bold text-stone-900">{groupName || 'Bolti Bahi'}</h1>
        <p className="mt-2 text-lg text-stone-600">
          Har didi apni rakam bolegi, app padh kar sunayegi, aur "haan" ke baad hi likhegi.
        </p>
      </header>
      <StatusBanner messages={problems} />
      {error && <p className="rounded-2xl bg-rose-100 p-4 text-rose-900">{error}</p>}
      <Button className="py-6 text-2xl" onClick={onStart} disabled={busy}>
        {busy ? 'Shuru ho raha hai…' : '🎤 Meeting shuru karein'}
      </Button>
      <p className="text-center text-stone-500">Mic ki ijaazat maangi jaayegi, taaki app aapki awaaz sun sake.</p>
      <div className="flex justify-center gap-2">
        <Button kind="ghost" className="text-base" onClick={onSettings}>⚙️ Settings</Button>
        <Button kind="ghost" className="text-base" onClick={onReset} disabled={busy}>Reset demo</Button>
      </div>
    </div>
  )
}
