import { Check, Download, Play, Volume2, Wifi, WifiOff } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import type { Line } from '../store/types'
import { unlockAudio } from '../voice/chime'
import type { Speaker, VoiceInfo } from '../voice/types'
import { Badge, Button, Card } from './ui'
import { t as tt } from '../i18n'

export function VoicePicker({ speaker, sample, onChanged, onInstall }: {
  speaker: Speaker
  sample: Line
  onChanged: (voiceName: string | null) => void
  onInstall?: () => void
}) {
  const [voices, setVoices] = useState<VoiceInfo[]>([])
  const [auto, setAuto] = useState(speaker.selectedVoiceId() === null)
  const [playing, setPlaying] = useState<string | null>(null)

  const refresh = () => void speaker.listVoices().then(setVoices)
  useEffect(() => {
    refresh()
    const t = setTimeout(refresh, 1500)
    return () => clearTimeout(t)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  async function choose(id: string | null, play: boolean) {
    unlockAudio()
    speaker.setVoice(id)
    setAuto(id === null)
    refresh()
    onChanged(speaker.voiceName())
    if (play) {
      setPlaying(id ?? 'auto')
      speaker.cancel()
      await speaker.speak(sample)
      setPlaying(null)
    }
  }

  return (
    <Card className="space-y-3.5 lg:col-span-2">
      <h2 className="flex items-center gap-2 text-[1.25rem] font-semibold text-ink">
        <Volume2 className="size-5 text-primary" aria-hidden />
        {tt('Awaaz (Hindi voice)')}
      </h2>
      <p className="text-[0.9375rem] text-ink-soft">
        {tt('Sabse saaf awaaz apne aap chuni jaati hai. “Google हिन्दी” sabse natural hai, par internet chahiye; internet na ho to app khud on-device awaaz par chali jaati hai.')}
      </p>
      {voices.length === 0 ? (
        onInstall ? (
          <div className="space-y-2.5 rounded-2xl border border-turmeric/50 bg-turmeric-soft p-4 text-[0.9375rem] text-ink">
            <p>{tt('Is phone mein Hindi awaaz nahi mili. Har line screen par badi likhi aayegi. Ek baar Hindi awaaz download kijiye; uske baad bina internet chalegi.')}</p>
            <Button kind="secondary" icon={Download} onClick={onInstall}>{tt('Hindi awaaz download kijiye')}</Button>
          </div>
        ) : (
          <p className="rounded-2xl border border-turmeric/50 bg-turmeric-soft p-4 text-[0.9375rem] text-ink">
            {tt('Is browser mein Hindi awaaz nahi mili. Har line screen par badi likhi aayegi. Chrome ya Edge mein kholiye.')}
          </p>
        )
      ) : (
        <ul className="space-y-2">
          <li>
            <VoiceRow
              label={tt('Apne aap (sabse achhi)')}
              detail={auto ? `Abhi: ${voices.find((v) => v.selected)?.name ?? '-'}` : 'Sabse achhi awaaz khud chuni jaayegi'}
              selected={auto}
              playing={playing === 'auto'}
              onSelect={() => void choose(null, false)}
              onPlay={() => void choose(null, true)}
            />
          </li>
          {voices.map((v) => (
            <li key={v.id}>
              <VoiceRow
                label={v.name}
                detail={v.lang}
                badges={
                  <>
                    {v.recommended && <Badge tone="green">{tt('Sabse achhi')}</Badge>}
                    {v.local ? (
                      <Badge><WifiOff className="size-3" aria-hidden /> {tt('Offline bhi')}</Badge>
                    ) : (
                      <Badge tone="primary"><Wifi className="size-3" aria-hidden /> {tt('Online')}</Badge>
                    )}
                  </>
                }
                selected={!auto && v.selected}
                playing={playing === v.id}
                onSelect={() => void choose(v.id, false)}
                onPlay={() => void choose(v.id, true)}
              />
            </li>
          ))}
        </ul>
      )}
      <p className="text-[0.875rem] text-ink-soft">
        {tt('Mac par behtar offline awaaz: System Settings → Accessibility → Spoken Content → System voice → Manage voices → Hindi → “Lekha (Enhanced)” download kijiye, phir yeh page reload kijiye.')}
      </p>
    </Card>
  )
}

function VoiceRow({ label, detail, badges, selected, playing, onSelect, onPlay }: {
  label: string
  detail: string
  badges?: ReactNode
  selected: boolean
  playing: boolean
  onSelect: () => void
  onPlay: () => void
}) {
  return (
    <div
      className={`flex items-center gap-3 rounded-2xl border-2 p-3 transition ${
        selected ? 'border-primary bg-sage/45' : 'border-line bg-surface'
      }`}
    >
      <button type="button" onClick={onSelect} aria-pressed={selected} className="flex min-h-12 min-w-0 flex-1 items-center gap-3 text-left">
        <span className={`flex size-6 shrink-0 items-center justify-center rounded-full ${selected ? 'bg-primary text-surface' : 'border border-line bg-ivory'}`}>
          {selected && <Check className="size-4" aria-hidden />}
        </span>
        <span className="min-w-0">
          <span className="block truncate text-[1rem] font-semibold text-ink" lang="hi">{tt(label)}</span>
          <span className="flex flex-wrap items-center gap-1.5 text-[0.875rem] text-ink-soft">{detail} {badges}</span>
        </span>
      </button>
      <button
        type="button"
        onClick={onPlay}
        aria-label={tt('{0}: sun kar dekhiye', label)}
        className={`inline-flex min-h-11 shrink-0 items-center gap-1.5 rounded-xl px-3 text-[0.875rem] font-semibold text-surface transition ${
          playing ? 'animate-pulse bg-primary-deep' : 'bg-primary hover:bg-primary-deep'
        }`}
      >
        <Play className="size-4" aria-hidden />
        <span>{tt('Suniye')}</span>
      </button>
    </div>
  )
}
