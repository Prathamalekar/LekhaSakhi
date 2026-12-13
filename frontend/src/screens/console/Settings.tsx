// Console Settings (section 5): group rules, browser capabilities, voice picker,
// server engines status, the group profile (with the VO link) and the cut-off sheet, and reset.
import { Building2, FileSpreadsheet, KeyRound, MonitorSmartphone, QrCode, RotateCcw, Save, Sparkles, Trash2, Users } from 'lucide-react'
import { useEffect, useState } from 'react'
import { AppShell, PageTitle, type NavTarget } from '../../components/AppShell'
import { Badge, Button, Card, ErrorNote, Field, inputClass } from '../../components/ui'
import { VoicePicker } from '../../components/VoicePicker'
import * as session from '../../store/session'
import { canInstallVoice, installHindiVoice } from '../../store/speech'
import type { Config, Group, GroupIn, Line } from '../../store/types'
import type { Capabilities } from '../../voice/capabilities'
import type { Speaker } from '../../voice/types'
import { t as tt } from '../../i18n'

const NAMES: Record<string, string> = {
  browser: 'Browser (Chrome / Edge)',
  server: 'Apna server (IndicConformer)',
  sarvam: 'Sarvam',
  wispr: 'Wispr Flow',
  gemini: 'Gemini',
  template: 'Template (bina AI)',
  none: 'Band',
  ocr_server: 'Apna OCR server',
  google_vision: 'Google Cloud Vision',
  phone: 'Phone ne padha (bina server)',
  twilio_whatsapp: 'Twilio WhatsApp',
  twilio_call: 'Twilio call',
  razorpay: 'Razorpay',
  upi_link: 'UPI link (haan se)',
}

function Status({ value }: { value: string }) {
  return <Badge tone={value === 'ready' ? 'green' : 'stone'}>{value}</Badge>
}

export function Settings({ group, caps, busy, onSaveGroup, onReset, onNav, speaker, voiceSample, onVoiceChanged, onProfile, onCutoff, onQrTransfer }: {
  group: Group | null
  caps: Capabilities
  busy: boolean
  onSaveGroup: (g: GroupIn) => Promise<void>
  onReset: (withDemo: boolean) => void
  onNav: (target: NavTarget) => void
  speaker: Speaker
  voiceSample: Line
  onVoiceChanged: (voiceName: string | null) => void
  onProfile?: () => void
  onCutoff?: () => void
  onQrTransfer?: () => void
}) {
  const [config, setConfig] = useState<Config | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)
  const [form, setForm] = useState({
    name: group?.name ?? '',
    savings: String(group?.savings_per_meeting ?? 100),
    rate: String(group?.interest_rate_percent_per_month ?? 1),
    fund: String(group?.opening_earnings ?? 0),
  })
  useEffect(() => { session.config().then(setConfig).catch(() => setError('Server se config nahi mili.')) }, [])
  const valid =
    form.name.trim() &&
    /^\d+$/.test(form.savings) &&
    /^\d+$/.test(form.rate) &&
    Number(form.rate) <= 10 &&
    /^\d+$/.test(form.fund)

  async function save() {
    if (!valid || !group) return
    setSaved(false)
    try {
      await onSaveGroup({
        name: form.name.trim(),
        savings_per_meeting: Number(form.savings),
        interest_rate_percent_per_month: Number(form.rate),
        meeting_frequency: group.meeting_frequency as GroupIn['meeting_frequency'],
        opening_earnings: Number(form.fund),
      })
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
    ['Sunna (speech-to-text)', 'stt'],
    ['Bolna (text-to-speech)', 'tts'],
    ['Bolkar notes likhna', 'dictate'],
    ['Ulajhe vaakya ke liye AI helper', 'llm_helper'],
    ['Baithak ke notes (Gemini)', 'notes'],
    ['Passbook photo padhna (OCR)', 'ocr'],
    ['WhatsApp sandesh', 'whatsapp'],
    ['Phone call par balance', 'calls'],
    ['UPI bhugtaan', 'upi'],
  ]

  return (
    <AppShell groupName={group?.name} active="settings" onNav={group ? onNav : undefined}>
      <PageTitle title={tt('Settings')} subtitle={config ? tt('Version {0}', config.version) : undefined} />
      <ErrorNote>{error}</ErrorNote>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        {group && (
          <Card className="space-y-4">
            <h2 className="flex items-center gap-2 text-[1.25rem] font-semibold text-ink">
              <Users className="size-5 text-primary" aria-hidden /> {tt('Samooh')}
            </h2>
            <Field label={tt('Naam')}>
              <input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} className={inputClass} />
            </Field>
            <div className="grid grid-cols-1 items-end gap-3.5 sm:grid-cols-2">
              <Field label={tt('Har meeting ki bachat (₹)')}>
                <input inputMode="numeric" value={form.savings} onChange={(e) => setForm({ ...form, savings: e.target.value })} className={`${inputClass} tabular-nums`} />
              </Field>
              <Field label={tt('Byaaj (% mahina)')}>
                <input inputMode="numeric" value={form.rate} onChange={(e) => setForm({ ...form, rate: e.target.value })} className={`${inputClass} tabular-nums`} />
              </Field>
            </div>
            <Field
              label={tt('Pehle ki kamaai: byaaj + jurmana (₹)')}
              hint={tt('App se pehle samooh ne byaaj aur jurmane se jo kamaaya. Khaata = kul bachat + kamaai − baaki loan; yeh apne aap ginta hai.')}
            >
              <input inputMode="numeric" value={form.fund} onChange={(e) => setForm({ ...form, fund: e.target.value })} className={`${inputClass} tabular-nums`} />
            </Field>
            <div className="flex flex-wrap items-center gap-3">
              <Button icon={Save} disabled={!valid || busy} onClick={() => void save()}>{tt('Save')}</Button>
              {saved && <Badge tone="green">{tt('Save ho gaya')}</Badge>}
            </div>
          </Card>
        )}

        <Card className="space-y-3">
          <h2 className="flex items-center gap-2 text-[1.25rem] font-semibold text-ink">
            <MonitorSmartphone className="size-5 text-primary" aria-hidden /> {tt('Is browser mein')}
          </h2>
          <ul className="divide-y divide-line">
            {checks.map(([label, value]) => (
              <li key={label} className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-[0.9375rem]">
                <span className="min-w-0 text-ink">{tt(label)}</span>
                <Status value={value} />
              </li>
            ))}
          </ul>
        </Card>

        {group && (onProfile || onCutoff || onQrTransfer) && (
          <Card className="space-y-3 lg:col-span-2">
            <h2 className="text-[1.125rem] font-semibold text-ink">{tt('Samooh aur purana hisaab')}</h2>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              {onProfile && (
                <Button kind="secondary" icon={Building2} className="w-full justify-start" onClick={onProfile}>
                  {tt('Samooh profile: bank khaata, niyam, VO se jodiye')}
                </Button>
              )}
              {onCutoff && (
                <Button kind="secondary" icon={FileSpreadsheet} className="w-full justify-start" onClick={onCutoff}>
                  {tt('Cut-off sheet: purani kitaab ka hisaab')}
                </Button>
              )}
              {onQrTransfer && (
                <Button kind="secondary" icon={QrCode} className="w-full justify-start" onClick={onQrTransfer}>
                  {tt('QR se data: bina internet meeting ka hisaab bhejiye ya lijiye')}
                </Button>
              )}
            </div>
          </Card>
        )}

        <VoicePicker
          speaker={speaker}
          sample={voiceSample}
          onChanged={onVoiceChanged}
          onInstall={canInstallVoice() ? () => void installHindiVoice() : undefined}
        />

        {config && engines.map(([title, key]) => {
          const p = config.providers[key]
          if (!p) return null
          return (
            <Card key={key} className="space-y-3">
              <h2 className="flex items-center gap-2 text-[1.125rem] font-semibold text-ink">
                <KeyRound className="size-5 text-primary" aria-hidden /> {tt(title)}
              </h2>
              <p className="text-[0.9375rem] text-ink-soft">
                {tt('Abhi chal raha hai:')} <b className="text-ink">{NAMES[p.active] ?? p.active}</b>
              </p>
              <ul className="divide-y divide-line">
                {Object.entries(p.options).map(([name, value]) => (
                  <li key={name} className="flex flex-wrap items-center justify-between gap-2 py-2 text-[0.9375rem]">
                    <span className="min-w-0 text-ink">{NAMES[name] ?? name}</span>
                    <Status value={value} />
                  </li>
                ))}
              </ul>
            </Card>
          )
        })}

        <Card className="space-y-3 border-out/30 lg:col-span-2">
          <h2 className="flex items-center gap-2 text-[1.125rem] font-semibold text-out">
            <RotateCcw className="size-5" aria-hidden /> {tt('Shuru se')}
          </h2>
          <p className="text-[0.9375rem] text-ink-soft">
            {tt('Sab mita dega: samooh, sadasya, meetings aur itihaas. Yeh wapas nahi aayega.')}
          </p>
          <div className="flex flex-wrap gap-3">
            <Button kind="danger" icon={Trash2} disabled={busy} onClick={() => onReset(false)}>{tt('Sab mitaakar shuru karein')}</Button>
            <Button kind="secondary" icon={Sparkles} disabled={busy} onClick={() => onReset(true)}>{tt('Demo samooh load karein')}</Button>
          </div>
        </Card>
      </div>

      <p className="text-[0.875rem] text-ink-soft">
        {tt('Keys sirf server ke .env mein rehti hain, kabhi browser mein nahi. Paisa hamesha hamara apna code ginta hai, AI nahi.')}
      </p>
    </AppShell>
  )
}
