// Language and voice (section 11.2): her language, how fast Sakhi speaks, how big the text is, which
// voice, and what the phone keeps for working with no internet: its own small model that understands
// her, and Android's Hindi pack for listening.
import { Download } from 'lucide-react'
import { useEffect, useState } from 'react'
import { PhoneFrame } from '../../components/PhoneFrame'
import { Button } from '../../components/ui'
import * as model from '../../store/intentModel'
import { chooseLanguage, languages } from '../../store/language'
import { downloadListeningPack, listeningPack, type ListeningPack } from '../../store/speech'
import type { Me } from '../../store/types'
import {
  RATES, language, setSpeechRate, setTextSize, speechRate, textSize, type Language, type TextSize,
} from '../../voice/preferences'
import { say } from '../../voice/readback'
import type { Speaker, VoiceInfo } from '../../voice/types'

type ModelState =
  | { kind: 'checking' | 'absent' | 'loading' }
  | { kind: 'downloading'; fraction: number }
  | { kind: 'ready'; warmMs: number }
  | { kind: 'failed'; message: string }

const RATE_LABEL = ['Dheere', 'Theek', 'Tez']
const SIZE_LABEL: Record<TextSize, string> = { normal: 'Aam', large: 'Bada', larger: 'Aur bada' }
const LANGUAGE_NAME: Record<Language, string> = { hi: 'हिन्दी', mr: 'मराठी' }
const LANGUAGES: [Language, string, boolean][] = languages().map(({ code, ready }) =>
  [code, ready ? LANGUAGE_NAME[code] : `${LANGUAGE_NAME[code]} (jald)`, ready])
const megabytes = (bytes: number) => Math.round(bytes / 1_000_000)

function Choice<T extends string | number>({ options, value, onPick }: { options: [T, string, boolean?][]; value: T; onPick: (v: T) => void }) {
  return (
    <div className="grid gap-2" style={{ gridTemplateColumns: `repeat(${options.length}, minmax(0, 1fr))` }}>
      {options.map(([v, label, enabled = true]) => (
        <button key={String(v)} type="button" disabled={!enabled} onClick={() => onPick(v)}
          className={`min-h-12 rounded-xl ring-1 disabled:opacity-50 ${value === v ? 'bg-emerald-700 text-white ring-emerald-700' : 'bg-white ring-stone-300'}`}>
          {label}
        </button>
      ))}
    </div>
  )
}

export function Settings({ me, speaker, onBack }: { me: Me; speaker: Speaker; onBack: () => void }) {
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
    <PhoneFrame title="Bhasha aur awaaz" who={me.name} online={null} speaker={speaker} help={say('me_help_settings')} onBack={onBack}>
      <section className="space-y-2">
        <h2 className="font-bold">Bhasha</h2>
        <Choice options={LANGUAGES} value={lang} onPick={(l) => { chooseLanguage(l); setLang(l); speaker.cancel(); void speaker.speak(say('me_voice_sample')) }} />
      </section>
      <section className="space-y-2">
        <h2 className="font-bold">Awaaz ki raftaar</h2>
        <Choice options={RATES.map((r, i) => [r, RATE_LABEL[i]] as [number, string])} value={rate} onPick={pickRate} />
      </section>
      <section className="space-y-2">
        <h2 className="font-bold">Akshar</h2>
        <Choice options={(Object.keys(SIZE_LABEL) as TextSize[]).map((s) => [s, SIZE_LABEL[s]] as [TextSize, string])} value={size}
          onPick={(s) => { setTextSize(s); setSize(s) }} />
      </section>
      {voices.length > 1 && (
        <section className="space-y-2">
          <h2 className="font-bold">Awaaz</h2>
          {voices.map((v) => (
            <button key={v.id} type="button" onClick={() => { speaker.setVoice(v.id); setVoices(voices.map((x) => ({ ...x, selected: x.id === v.id }))); void speaker.speak(say('me_voice_sample')) }}
              className={`flex min-h-12 w-full items-center rounded-xl px-3 ring-1 ${v.selected ? 'bg-emerald-50 ring-emerald-600' : 'bg-white ring-stone-300'}`}>
              {v.name}{v.recommended ? ' (sabse achhi)' : ''}
            </button>
          ))}
        </section>
      )}
      <section className="space-y-2 rounded-2xl bg-white p-4 shadow-sm ring-1 ring-stone-200">
        <h2 className="font-bold">Bina internet</h2>
        {state.kind === 'absent' && (
          <Button kind="secondary" icon={Download} onClick={() => void download()}>
            Samajhne ka model ({megabytes(model.MODEL_BYTES)} MB, ek baar)
          </Button>
        )}
        {state.kind === 'downloading' && <p>Model aa raha hai… {Math.round(state.fraction * 100)}%</p>}
        {state.kind === 'loading' && <p>Phone ka model khul raha hai…</p>}
        {state.kind === 'ready' && <p>Phone ka model taiyaar hai: bina internet bhi samjhegi ({state.warmMs} ms).</p>}
        {state.kind === 'failed' && <p className="text-amber-800">{state.message}</p>}
        {pack === 'available' && (
          <Button kind="secondary" icon={Download} onClick={() => { setPack('asking'); void downloadListeningPack().then(setPack) }}>
            Hindi sunne ka pack
          </Button>
        )}
        {(pack === 'pending' || pack === 'asking') && <p>Hindi sunne ka pack phone utaar raha hai (Wi-Fi par). Tab tak internet se sunegi.</p>}
        {pack === 'installed' && <p>Hindi sunne ka pack phone mein hai: bina internet bhi sunegi.</p>}
      </section>
    </PhoneFrame>
  )
}
