// Language and voice (section 5 & section 11.2): language (hi/mr keeping existing ready/jald logic),
// speech speed, text size (rem-scaled), voice choice, offline packs, and how her messages come
// (screens/shared/MessageChoices: written, voice note or none; language; hour).
import { Check, Download, Gauge, Languages, Type, Volume2, WifiOff } from 'lucide-react'
import { useEffect, useState } from 'react'
import { PhoneFrame } from '../../components/PhoneFrame'
import { MessageChoices } from '../shared/MessageChoices'
import { Badge, Button, Card } from '../../components/ui'
import * as model from '../../store/intentModel'
import { chooseLanguage, languages } from '../../store/language'
import { downloadListeningPack, listeningPack, type ListeningPack } from '../../store/speech'
import type { Me } from '../../store/types'
import {
  RATES,
  language,
  setSpeechRate,
  setTextSize,
  speechRate,
  textSize,
  type Language,
  type TextSize,
} from '../../voice/preferences'
import { say } from '../../voice/readback'
import type { Listener, Speaker, VoiceInfo } from '../../voice/types'
import { t as tt } from '../../i18n'

type ModelState =
  | { kind: 'checking' | 'absent' | 'loading' }
  | { kind: 'downloading'; fraction: number }
  | { kind: 'ready'; warmMs: number }
  | { kind: 'failed'; message: string }

const RATE_LABEL = ['Dheere', 'Theek', 'Tez']
const SIZE_LABEL: Record<TextSize, string> = { normal: 'Aam', large: 'Bada', larger: 'Aur bada' }
const LANGUAGE_NAME: Record<Language, string> = { hi: 'हिन्दी', mr: 'मराठी' }
const LANGUAGES: [Language, string, boolean][] = languages().map(({ code, ready }) => [
  code,
  ready ? LANGUAGE_NAME[code] : `${LANGUAGE_NAME[code]} (jald)`,
  ready,
])
const megabytes = (bytes: number) => Math.round(bytes / 1_000_000)

function Choice<T extends string | number>({
  options,
  value,
  onPick,
  langAttr,
}: {
  options: [T, string, boolean?][]
  value: T
  onPick: (v: T) => void
  langAttr?: (v: T) => string | undefined
}) {
  return (
    <div className="grid gap-2.5" style={{ gridTemplateColumns: `repeat(${options.length}, minmax(0, 1fr))` }}>
      {options.map(([v, label, enabled = true]) => {
        const selected = value === v
        return (
          <button
            key={String(v)}
            type="button"
            disabled={!enabled}
            aria-pressed={selected}
            lang={langAttr?.(v)}
            onClick={() => onPick(v)}
            className={`min-h-[3.25rem] rounded-2xl border px-3 py-2 text-[1rem] font-semibold transition disabled:cursor-not-allowed disabled:bg-sage/45 disabled:text-ink-soft ${
              selected
                ? 'border-primary bg-primary text-surface shadow-[var(--shadow-card)]'
                : 'border-line bg-ivory text-ink hover:bg-sage/40'
            }`}
          >
            {tt(label)}
          </button>
        )
      })}
    </div>
  )
}

export function Settings({ me, speaker, listener, onBack }: {
  me: Me
  speaker: Speaker
  listener: Listener | null
  onBack: () => void
}) {
  const [rate, setRate] = useState(speechRate())
  const [size, setSize] = useState<TextSize>(textSize())
  const [lang, setLang] = useState<Language>(language())
  const [voices, setVoices] = useState<VoiceInfo[]>([])
  const [pack, setPack] = useState<ListeningPack | 'asking'>('unknown')
  const [state, setState] = useState<ModelState>({ kind: 'checking' })

  async function load() {
    setState({ kind: 'loading' })
    try {
      setState({ kind: 'ready', warmMs: (await model.loadModel()).warmMs })
    } catch (err) {
      setState({ kind: 'failed', message: err instanceof Error ? err.message : String(err) })
    }
  }

  useEffect(() => {
    let alive = true
    void speaker.listVoices().then((v) => { if (alive) setVoices(v) })
    void listeningPack().then((p) => { if (alive) setPack(p) })
    void model.modelKept().then((kept) => {
      if (!alive) return
      if (kept) void load()
      else setState({ kind: 'absent' })
    })
    return () => { alive = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  async function download() {
    setState({ kind: 'downloading', fraction: 0 })
    try {
      await model.downloadModel((fraction) => setState({ kind: 'downloading', fraction }))
      await load()
    } catch (err) {
      setState({ kind: 'failed', message: err instanceof Error ? err.message : String(err) })
    }
  }

  function pickRate(r: number) {
    setSpeechRate(r)
    setRate(r)
    speaker.cancel()
    void speaker.speak(say('me_voice_sample'))
  }

  return (
    <PhoneFrame
      title={tt('Bhasha aur awaaz')}
      who={me.name}
      online={null}
      speaker={speaker}
      help={say('me_help_settings')}
      onBack={onBack}
    >
      <Card className="space-y-3">
        <h2 className="flex items-center gap-2 text-[1.125rem] font-semibold text-ink">
          <Languages className="size-5 text-primary" aria-hidden />
          {tt('Bhasha')}
        </h2>
        <Choice
          options={LANGUAGES}
          value={lang}
          langAttr={(l) => l}
          onPick={(l) => {
            chooseLanguage(l)
            setLang(l)
            speaker.cancel()
            void speaker.speak(say('me_voice_sample'))
          }}
        />
      </Card>

      {me.member_id && <MessageChoices memberId={me.member_id} speaker={speaker} listener={listener} />}

      <Card className="space-y-3">
        <h2 className="flex items-center gap-2 text-[1.125rem] font-semibold text-ink">
          <Gauge className="size-5 text-primary" aria-hidden />
          {tt('Awaaz ki raftaar')}
        </h2>
        <Choice
          options={RATES.map((r, i) => [r, RATE_LABEL[i]] as [number, string])}
          value={rate}
          onPick={pickRate}
        />
      </Card>

      <Card className="space-y-3">
        <h2 className="flex items-center gap-2 text-[1.125rem] font-semibold text-ink">
          <Type className="size-5 text-primary" aria-hidden />
          {tt('Akshar ka aakaar')}
        </h2>
        <Choice
          options={(Object.keys(SIZE_LABEL) as TextSize[]).map((s) => [s, SIZE_LABEL[s]] as [TextSize, string])}
          value={size}
          onPick={(s) => { setTextSize(s); setSize(s) }}
        />
      </Card>

      {voices.length > 1 && (
        <Card className="space-y-2.5">
          <h2 className="flex items-center gap-2 text-[1.125rem] font-semibold text-ink">
            <Volume2 className="size-5 text-primary" aria-hidden />
            {tt('Awaaz chuniye')}
          </h2>
          <div className="space-y-2">
            {voices.map((v) => (
              <button
                key={v.id}
                type="button"
                aria-pressed={v.selected}
                onClick={() => {
                  speaker.setVoice(v.id)
                  setVoices(voices.map((x) => ({ ...x, selected: x.id === v.id })))
                  void speaker.speak(say('me_voice_sample'))
                }}
                className={`flex min-h-12 w-full items-center justify-between gap-3 rounded-2xl border px-3.5 py-2.5 text-left transition ${
                  v.selected
                    ? 'border-primary bg-sage/60 font-semibold text-primary-deep'
                    : 'border-line bg-ivory text-ink hover:bg-sage/30'
                }`}
              >
                <span className="min-w-0 flex-1 truncate">
                  {v.name}{v.recommended ? tt(' (sabse achhi)') : ''}
                </span>
                {v.selected && <Check className="size-5 shrink-0 text-primary" aria-hidden />}
              </button>
            ))}
          </div>
        </Card>
      )}

      <Card className="space-y-3">
        <div className="flex items-center justify-between gap-2">
          <h2 className="flex items-center gap-2 text-[1.125rem] font-semibold text-ink">
            <WifiOff className="size-5 text-primary" aria-hidden />
            {tt('Bina internet')}
          </h2>
          {state.kind === 'ready' && <Badge tone="green">{tt('Taiyaar')}</Badge>}
        </div>

        {state.kind === 'absent' && (
          <Button kind="secondary" icon={Download} className="w-full" onClick={() => void download()}>
            {tt('Samajhne ka model (')}{megabytes(model.MODEL_BYTES)} {tt('MB, ek baar)')}
          </Button>
        )}
        {state.kind === 'downloading' && (
          <div className="space-y-2">
            <p className="text-[0.9375rem] text-ink">{tt('Model aa raha hai…')} {Math.round(state.fraction * 100)}%</p>
            <div className="h-3 overflow-hidden rounded-full border border-line bg-ivory">
              <div className="h-full rounded-full bg-primary transition-all" style={{ width: `${Math.round(state.fraction * 100)}%` }} />
            </div>
          </div>
        )}
        {state.kind === 'loading' && <p className="text-[0.9375rem] text-ink-soft">{tt('Phone ka model khul raha hai…')}</p>}
        {state.kind === 'ready' && (
          <p className="text-[0.9375rem] text-ink-soft">
            {tt('Phone ka model taiyaar hai: bina internet bhi samjhegi (')}{state.warmMs} {tt('ms).')}
          </p>
        )}
        {state.kind === 'failed' && (
          <p className="rounded-xl bg-turmeric-soft px-3 py-2 text-[0.9375rem] text-ink">{state.message}</p>
        )}

        {pack === 'available' && (
          <Button
            kind="secondary"
            icon={Download}
            className="w-full"
            onClick={() => { setPack('asking'); void downloadListeningPack().then(setPack) }}
          >
            {tt('Hindi sunne ka pack')}
          </Button>
        )}
        {(pack === 'pending' || pack === 'asking') && (
          <p className="text-[0.9375rem] text-ink-soft">
            {tt('Hindi sunne ka pack phone utaar raha hai (Wi-Fi par). Tab tak internet se sunegi.')}
          </p>
        )}
        {pack === 'installed' && (
          <p className="text-[0.9375rem] text-in font-medium">
            {tt('Hindi sunne ka pack phone mein hai: bina internet bhi sunegi.')}
          </p>
        )}
      </Card>
    </PhoneFrame>
  )
}
