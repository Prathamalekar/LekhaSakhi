import { KeyRound, MonitorSmartphone, RotateCcw, Save, Sparkles, Trash2, Users } from 'lucide-react'
import { useEffect, useState } from 'react'
import * as session from '../../store/session'
import { canInstallVoice, installHindiVoice } from '../../store/speech'
import type { Config, Group, GroupIn } from '../../store/types'
import { AppShell, PageTitle, type NavTarget } from '../../components/AppShell'
import { Badge, Button, Card, ErrorNote, Field, inputClass } from '../../components/ui'
import type { Capabilities } from '../../voice/capabilities'
import type { Speaker } from '../../voice/types'
import { VoicePicker } from '../../components/VoicePicker'
import type { Line } from '../../store/types'

const NAMES: Record<string, string> = {
  browser: 'Browser (Chrome / Edge)', server: 'Apna server (IndicConformer)', sarvam: 'Sarvam', wispr: 'Wispr Flow',
  gemini: 'Gemini', template: 'Template (bina AI)', none: 'Band',
  ocr_server: 'Apna OCR server', google_vision: 'Google Cloud Vision', phone: 'Phone ne padha (bina server)',
  twilio_whatsapp: 'Twilio WhatsApp', twilio_call: 'Twilio call', razorpay: 'Razorpay', upi_link: 'UPI link (haan se)',
}

function Status({ value }: { value: string }) {
  return <Badge tone={value === 'ready' ? 'green' : 'stone'}>{value}</Badge>
}

/** Group rules, which engines are on ("key not set", never an error page), and start over. Keys are never shown. */
export function Settings({ group, caps, busy, onSaveGroup, onReset, onNav, speaker, voiceSample, onVoiceChanged }: {
  group: Group | null
  caps: Capabilities
  busy: boolean
  onSaveGroup: (g: GroupIn) => Promise<void>
  onReset: (withDemo: boolean) => void
  onNav: (target: NavTarget) => void
  speaker: Speaker
  voiceSample: Line
  onVoiceChanged: (voiceName: string | null) => void
}) {
  const [config, setConfig] = useState<Config | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)
  const [form, setForm] = useState({
    name: group?.name ?? '', savings: String(group?.savings_per_meeting ?? 100), rate: String(group?.interest_rate_percent_per_month ?? 1),
    fund: String(group?.opening_earnings ?? 0),
  })
  useEffect(() => { session.config().then(setConfig).catch(() => setError('Server se config nahi mili.')) }, [])
  const valid = form.name.trim() && /^\d+$/.test(form.savings) && /^\d+$/.test(form.rate) && Number(form.rate) <= 10 && /^\d+$/.test(form.fund)

  async function save() {
    if (!valid || !group) return
    setSaved(false)
    try {
      await onSaveGroup({ name: form.name.trim(), savings_per_meeting: Number(form.savings),
        interest_rate_percent_per_month: Number(form.rate), meeting_frequency: group.meeting_frequency as GroupIn['meeting_frequency'],
        opening_earnings: Number(form.fund) })
      setSaved(true)
    } catch {
      setError('Samooh save nahi hua.')
    }
  }

  const checks: Array<[string, string]> = [
    ['Awaaz pehchaan (Chrome/Edge)', caps.recognition ? 'ready' : 'not available'],
    ['Surakshit page (localhost/https)', caps.secure ? 'ready' : 'mic blocked'],
    ['Mic ki ijaazat', caps.mic === 'unknown' ? 'meeting shuru karne par' : caps.mic === 'granted' ? 'ready' : 'denied'],
    ['Hindi awaaz', caps.hindiVoice ?? (caps.mic === 'unknown' ? 'meeting shuru karne par' : 'nahi mili: line screen par')],
  ]
  const engines: Array<[string, keyof Config['providers']]> = [
    ['Sunna (speech-to-text)', 'stt'], ['Bolna (text-to-speech)', 'tts'], ['Bolkar notes likhna', 'dictate'],
    ['Ulajhe vaakya ke liye AI helper', 'llm_helper'], ['Baithak ke notes (Gemini)', 'notes'],
    ['Passbook photo padhna (OCR)', 'ocr'], ['WhatsApp sandesh', 'whatsapp'], ['Phone call par balance', 'calls'],
    ['UPI bhugtaan', 'upi'],
  ]

  return (
    <AppShell groupName={group?.name} active="settings" onNav={group ? onNav : undefined}>
      <PageTitle title="Settings" subtitle={config ? `Version ${config.version}` : undefined} />
      <ErrorNote>{error}</ErrorNote>
      <div className="grid gap-5 lg:grid-cols-2">
        {group && (
          <Card className="space-y-4">
            <h2 className="flex items-center gap-2 text-xl font-bold"><Users className="size-5 text-emerald-700" aria-hidden /> Samooh</h2>
            <Field label="Naam"><input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} className={inputClass} /></Field>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Har meeting ki bachat (₹)"><input inputMode="numeric" value={form.savings} onChange={(e) => setForm({ ...form, savings: e.target.value })} className={inputClass} /></Field>
              <Field label="Byaaj (% mahina)"><input inputMode="numeric" value={form.rate} onChange={(e) => setForm({ ...form, rate: e.target.value })} className={inputClass} /></Field>
            </div>
            <Field label="Pehle ki kamaai: byaaj + jurmana (₹)" hint="App se pehle samooh ne byaaj aur jurmane se jo kamaaya. Khaata = kul bachat + kamaai − baaki loan; yeh apne aap ginta hai.">
              <input inputMode="numeric" value={form.fund} onChange={(e) => setForm({ ...form, fund: e.target.value })} className={`${inputClass} tabular-nums`} />
            </Field>
            <div className="flex items-center gap-3">
              <Button icon={Save} disabled={!valid || busy} onClick={() => void save()}>Save</Button>
              {saved && <Badge tone="green">Save ho gaya</Badge>}
            </div>
          </Card>
        )}

        <Card className="space-y-3">
          <h2 className="flex items-center gap-2 text-xl font-bold"><MonitorSmartphone className="size-5 text-emerald-700" aria-hidden /> Is browser mein</h2>
          <ul className="space-y-2.5">
            {checks.map(([label, value]) => (
              <li key={label} className="flex items-center justify-between gap-3"><span>{label}</span><Status value={value} /></li>
            ))}
          </ul>
        </Card>

        <VoicePicker speaker={speaker} sample={voiceSample} onChanged={onVoiceChanged}
          onInstall={canInstallVoice() ? () => void installHindiVoice() : undefined} />

        {config && engines.map(([title, key]) => {
          const p = config.providers[key]
          if (!p) return null
          return (
            <Card key={key} className="space-y-3">
              <h2 className="flex items-center gap-2 text-xl font-bold"><KeyRound className="size-5 text-emerald-700" aria-hidden /> {title}</h2>
              <p className="text-stone-500">Abhi chal raha hai: <b className="text-stone-800">{NAMES[p.active] ?? p.active}</b></p>
              <ul className="space-y-2.5">
                {Object.entries(p.options).map(([name, value]) => (
                  <li key={name} className="flex items-center justify-between gap-3"><span>{NAMES[name] ?? name}</span><Status value={value} /></li>
                ))}
              </ul>
            </Card>
          )
        })}

        <Card className="space-y-3 ring-rose-200">
          <h2 className="flex items-center gap-2 text-xl font-bold"><RotateCcw className="size-5 text-rose-600" aria-hidden /> Shuru se</h2>
          <p className="text-stone-600">Sab mita dega: samooh, sadasya, meetings aur itihaas. Yeh wapas nahi aayega.</p>
          <div className="flex flex-wrap gap-3">
            <Button kind="danger" icon={Trash2} disabled={busy} onClick={() => onReset(false)}>Sab mitaakar shuru karein</Button>
            <Button kind="secondary" icon={Sparkles} disabled={busy} onClick={() => onReset(true)}>Demo samooh load karein</Button>
          </div>
        </Card>
      </div>
      <p className="text-stone-500">Keys sirf server ke .env mein rehti hain, kabhi browser mein nahi. Paisa hamesha hamara apna code ginta hai, AI nahi.</p>
    </AppShell>
  )
}
