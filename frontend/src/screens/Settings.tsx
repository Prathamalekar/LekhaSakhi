import { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { Config } from '../api/types'
import { Button } from '../components/ui'
import type { Capabilities } from '../voice/capabilities'

const NAMES: Record<string, string> = {
  browser: 'Browser (Chrome / Edge)', sarvam: 'Sarvam', vosk: 'Vosk (offline)', anthropic: 'AI helper (Anthropic)',
}

function Badge({ value }: { value: string }) {
  const ok = value === 'ready'
  return (
    <span className={`rounded-full px-3 py-1 text-sm font-semibold ${ok ? 'bg-emerald-100 text-emerald-900' : 'bg-stone-200 text-stone-700'}`}>
      {value}
    </span>
  )
}

/** Which engines are on. A missing key shows "key not set", never an error page. Keys are never shown. */
export function Settings({ caps, onBack, onReset }: { caps: Capabilities; onBack: () => void; onReset: () => void }) {
  const [config, setConfig] = useState<Config | null>(null)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => { api.config().then(setConfig).catch(() => setError('Server se config nahi mili.')) }, [])

  const groups: Array<[string, keyof Config['providers']]> = [
    ['Sunna (speech-to-text)', 'stt'], ['Bolna (text-to-speech)', 'tts'], ['Ulajhe vaakya ke liye AI helper', 'llm_helper'],
  ]
  const checks: Array<[string, boolean | null, string]> = [
    ['Awaaz pehchaan (Chrome/Edge)', caps.recognition, caps.recognition ? 'ready' : 'not available'],
    ['Surakshit page (localhost/https)', caps.secure, caps.secure ? 'ready' : 'mic blocked'],
    ['Mic ki ijaazat', caps.mic === 'granted', caps.mic === 'unknown' ? 'abhi nahi poocha' : caps.mic === 'granted' ? 'ready' : 'denied'],
    ['Hindi awaaz', caps.hindiVoice !== null, caps.hindiVoice ?? (caps.mic === 'unknown' ? 'meeting shuru karne par' : 'nahi mili: line screen par')],
  ]

  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-5 p-6">
      <header className="flex items-center justify-between">
        <h1 className="text-3xl font-bold">Settings</h1>
        <Button kind="ghost" onClick={onBack}>← Wapas</Button>
      </header>
      {error && <p className="rounded-2xl bg-rose-100 p-4 text-rose-900">{error}</p>}
      <section className="rounded-3xl bg-white p-5 shadow-sm ring-1 ring-stone-200">
        <h2 className="mb-3 text-xl font-semibold">Is browser mein</h2>
        <ul className="space-y-2">
          {checks.map(([label, , value]) => (
            <li key={label} className="flex items-center justify-between gap-3"><span>{label}</span><Badge value={value} /></li>
          ))}
        </ul>
      </section>
      {config && groups.map(([title, key]) => {
        const p = config.providers[key]
        return (
          <section key={key} className="rounded-3xl bg-white p-5 shadow-sm ring-1 ring-stone-200">
            <h2 className="text-xl font-semibold">{title}</h2>
            <p className="mb-3 text-stone-500">Abhi chal raha hai: <b>{NAMES[p.active] ?? p.active}</b></p>
            <ul className="space-y-2">
              {Object.entries(p.options).map(([name, value]) => (
                <li key={name} className="flex items-center justify-between gap-3"><span>{NAMES[name] ?? name}</span><Badge value={value} /></li>
              ))}
            </ul>
          </section>
        )
      })}
      <p className="text-stone-500">
        Keys sirf server ke .env mein rehti hain, kabhi browser mein nahi. Paisa hamesha hamara apna code ginta hai, AI nahi.
        {config && ` Version ${config.version}.`}
      </p>
      <Button kind="secondary" className="self-start" onClick={onReset}>Reset demo</Button>
    </div>
  )
}
