import { Check, Download, Play, Volume2, Wifi, WifiOff } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import type { Line } from '../store/types'
import type { Speaker, VoiceInfo } from '../voice/types'
import { unlockAudio } from '../voice/chime'
import { Badge, Button, Card } from './ui'

/** Choose the Hindi voice. Automatic picks the best one (Google हिन्दी when online). Remembered on this device. */
export function VoicePicker({ speaker, sample, onChanged, onInstall }: {
  speaker: Speaker
  sample: Line
  onChanged: (voiceName: string | null) => void
  /** On the phone: open the speech engine's screen to download its Hindi voice. */
  onInstall?: () => void
}) {
  const [voices, setVoices] = useState<VoiceInfo[]>([])
  const [auto, setAuto] = useState(speaker.selectedVoiceId() === null)
  const [playing, setPlaying] = useState<string | null>(null)

  const refresh = () => void speaker.listVoices().then(setVoices)
  useEffect(() => {
    refresh()
    const t = setTimeout(refresh, 1500)           // Chrome adds its Google voices a moment later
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
    <Card className="space-y-3 lg:col-span-2">
      <h2 className="flex items-center gap-2 text-xl font-bold"><Volume2 className="size-5 text-emerald-700" aria-hidden /> Awaaz (Hindi voice)</h2>
      <p className="text-stone-600">
        Sabse saaf awaaz apne aap chuni jaati hai. "Google हिन्दी" sabse natural hai, par internet chahiye; internet na ho to
        app khud on-device awaaz par chali jaati hai.
      </p>
      {voices.length === 0 ? (
        onInstall ? (
          <div className="space-y-2 rounded-2xl bg-amber-50 p-3 text-amber-900">
            <p>Is phone mein Hindi awaaz nahi mili. Har line screen par badi likhi aayegi. Ek baar Hindi awaaz download kijiye; uske baad bina internet chalegi.</p>
            <Button kind="secondary" icon={Download} onClick={onInstall}>Hindi awaaz download kijiye</Button>
          </div>
        ) : (
          <p className="rounded-2xl bg-amber-50 p-3 text-amber-900">Is browser mein Hindi awaaz nahi mili. Har line screen par badi likhi aayegi. Chrome ya Edge mein kholiye.</p>
        )
      ) : (
        <ul className="space-y-2">
          <li>
            <VoiceRow label="Apne aap (sabse achhi)" detail={auto ? `Abhi: ${voices.find((v) => v.selected)?.name ?? '-'}` : 'Sabse achhi awaaz khud chuni jaayegi'}
              selected={auto} playing={playing === 'auto'} onSelect={() => void choose(null, false)} onPlay={() => void choose(null, true)} />
          </li>
          {voices.map((v) => (
            <li key={v.id}>
              <VoiceRow label={v.name} detail={v.lang}
                badges={<>
                  {v.recommended && <Badge tone="green">Sabse achhi</Badge>}
                  {v.local ? <Badge><WifiOff className="size-3" aria-hidden /> Offline bhi</Badge> : <Badge tone="sky"><Wifi className="size-3" aria-hidden /> Online</Badge>}
                </>}
                selected={!auto && v.selected} playing={playing === v.id}
                onSelect={() => void choose(v.id, false)} onPlay={() => void choose(v.id, true)} />
            </li>
          ))}
        </ul>
      )}
      <p className="text-sm text-stone-500">
        Mac par behtar offline awaaz: System Settings → Accessibility → Spoken Content → System voice → Manage voices →
        Hindi → "Lekha (Enhanced)" download kijiye, phir yeh page reload kijiye.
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
    <div className={`flex items-center gap-3 rounded-2xl p-3 ring-2 transition ${selected ? 'bg-emerald-50 ring-emerald-500' : 'bg-white ring-stone-200'}`}>
      <button type="button" onClick={onSelect} aria-pressed={selected} className="flex min-w-0 flex-1 items-center gap-3 text-left">
        <span className={`flex size-6 shrink-0 items-center justify-center rounded-full ${selected ? 'bg-emerald-600 text-white' : 'bg-stone-100'}`}>
          {selected && <Check className="size-4" aria-hidden />}
        </span>
        <span className="min-w-0">
          <span className="block truncate font-semibold" lang="hi">{label}</span>
          <span className="flex flex-wrap items-center gap-1.5 text-sm text-stone-500">{detail} {badges}</span>
        </span>
      </button>
      <button type="button" onClick={onPlay} aria-label={`${label}: sun kar dekhiye`}
        className={`flex size-11 shrink-0 items-center justify-center rounded-full text-white transition ${playing ? 'animate-pulse bg-sky-600' : 'bg-emerald-700 hover:bg-emerald-800'}`}>
        <Play className="size-5" aria-hidden />
      </button>
    </div>
  )
}
