// "Sandesh kaise aayein" (notify's set_preferences): how her messages come (a written WhatsApp
// message, a voice note for a member who does not read, or none), in which language, and the hour
// reminders come. She says it ("awaaz wala sandesh, shaam chhah baje") or taps it; the server hears
// it by fixed rules and reads it back; nothing changes until her "haan". Used on her own Settings
// screen and, helping her, in the console's WhatsApp card.
import { Mic, MessageCircle, Volume2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Button, Card, ErrorNote, inputClass } from '../../components/ui'
import { claimLocalMic } from '../../design/sakhiUi'
import { CHANNELS, REMIND_HOURS, hourLabel, wordsOf } from '../../flow/messages'
import * as messages from '../../store/messages'
import type { Id, Line, MessageChannel, MessagePreferences } from '../../store/types'
import { shown } from '../../store/types'
import type { Listener, Speaker } from '../../voice/types'
import { HaanCard } from '../me/HaanCard'
import { t as tt } from '../../i18n'

const LANGUAGES: [string, string][] = [['hi', 'हिन्दी'], ['mr', 'मराठी']]

function Pick<T extends string | number>({ options, value, onPick, label }: {
  options: [T, string][]
  value: T
  onPick: (v: T) => void
  label: string
}) {
  return (
    <div role="group" aria-label={tt(label)} className="grid gap-2" style={{ gridTemplateColumns: `repeat(${options.length}, minmax(0, 1fr))` }}>
      {options.map(([v, text]) => (
        <button
          key={String(v)}
          type="button"
          aria-pressed={value === v}
          onClick={() => onPick(v)}
          className={`min-h-12 rounded-2xl border px-2 text-[0.9375rem] font-semibold transition ${
            value === v ? 'border-primary bg-primary text-surface' : 'border-line bg-ivory text-ink hover:bg-sage/40'
          }`}
        >
          {text}
        </button>
      ))}
    </div>
  )
}

export function MessageChoices({ memberId, speaker, listener, helping = false }: {
  memberId: Id
  speaker: Speaker
  listener: Listener | null
  helping?: boolean            // someone else's phone (the console): the words say "didi", not "aap"
}) {
  const [now, setNow] = useState<MessagePreferences | null>(null)
  const [channel, setChannel] = useState<MessageChannel>('whatsapp')
  const [language, setLanguage] = useState('hi')
  const [hour, setHour] = useState(9)
  const [asking, setAsking] = useState<{ id: Id; line: Line } | null>(null)
  const [listening, setListening] = useState(false)
  const [heard, setHeard] = useState('')
  const [note, setNote] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [version, setVersion] = useState(0)

  useEffect(() => {
    let alive = true
    messages.preferences(memberId).then(
      (p) => {
        if (!alive) return
        setNow(p)
        setChannel(p.channel as MessageChannel)
        setLanguage(p.language)
        setHour(p.remind_hour)
      },
      (e) => { if (alive) setError(shown(e)) },
    )
    return () => { alive = false }
  }, [memberId, version])

  /** The server's read-back of a draft, said aloud; then HaanCard waits for her "haan". */
  async function readBack(body: Parameters<typeof messages.choose>[1]) {
    setError(null)
    setNote(null)
    try {
      const draft = await messages.choose(memberId, body)
      if (!draft.id) return
      const lines = draft.lines ?? []
      const line = { speak: lines.map((l) => l.speak).join(' '), show: lines.map((l) => l.show).join(' ') }
      setAsking({ id: draft.id, line })
    } catch (err) {
      setError(shown(err))
    }
  }

  async function speakChoices() {
    if (!listener) return
    const release = claimLocalMic()
    speaker.cancel()
    setListening(true)
    try {
      const said = await listener.listen({ timeoutMs: 8000, onInterim: setHeard })
      if (said.kind !== 'heard') return
      const words = wordsOf(said.alternatives)
      setHeard(words)
      if (words) await readBack({ words })
    } finally {
      setListening(false)
      release()
    }
  }

  async function answer(said: { text?: string; decision?: 'yes' | 'no' }) {
    if (!asking) return
    const r = await messages.answer(asking.id, said)
    speaker.cancel()
    void speaker.speak(r.line)
    if (r.result !== 'unclear') {
      setAsking(null)
      setNote(r.line.show)
      setVersion((v) => v + 1)
    }
  }

  const changed = now !== null && (channel !== now.channel || language !== now.language || hour !== now.remind_hour)

  return (
    <Card className="space-y-3.5">
      <div className="flex items-start justify-between gap-2">
        <h2 className="flex items-center gap-2 text-[1.125rem] font-semibold text-ink">
          <MessageCircle className="size-5 text-primary" aria-hidden />
          {tt('Sandesh kaise aayein')}
        </h2>
        {now && (
          <Button kind="ghost" icon={Volume2} className="min-h-10 px-3" ariaLabel={now.line.speak}
            onClick={() => { speaker.cancel(); void speaker.speak(now.line) }}>
            {tt('Suniye')}
          </Button>
        )}
      </div>
      {now && <p className="text-[0.9375rem] text-ink-soft">{now.line.show}</p>}

      {asking ? (
        <HaanCard line={asking.line} speaker={speaker} listener={listener} onAnswer={answer}
          onEdit={() => { void messages.answer(asking.id, { decision: 'no' }); setAsking(null) }} />
      ) : (
        <>
          {listener && (
            <Button kind="secondary" icon={Mic} className="w-full" disabled={listening} onClick={() => void speakChoices()}>
              {listening ? tt('Sun rahi hoon…') : helping ? tt('Didi boliye, jaise “awaaz wala sandesh, shaam 6 baje”') : tt('Boliye, jaise “awaaz wala sandesh, shaam 6 baje”')}
            </Button>
          )}
          {heard && <p className="text-[0.9375rem] italic text-ink-soft">“{heard}”</p>}

          <div className="space-y-1.5">
            <p className="text-[0.9375rem] font-medium text-ink">{tt('Kaisa sandesh')}</p>
            <Pick label={tt('Kaisa sandesh')} options={CHANNELS} value={channel} onPick={setChannel} />
            {channel === 'voice_note' && (
              <p className="text-[0.875rem] text-ink-soft">{tt('Raseed aur yaad WhatsApp par awaaz mein aayegi: padhna zaroori nahi.')}</p>
            )}
          </div>
          {channel !== 'none' && (
            <>
              <div className="space-y-1.5">
                <p className="text-[0.9375rem] font-medium text-ink">{tt('Kis bhasha mein')}</p>
                <Pick label={tt('Kis bhasha mein')} options={LANGUAGES} value={language} onPick={setLanguage} />
              </div>
              <label className="block space-y-1.5">
                <span className="text-[0.9375rem] font-medium text-ink">{tt('Yaad dilane ka samay')}</span>
                <select value={hour} onChange={(e) => setHour(Number(e.target.value))} className={inputClass}>
                  {REMIND_HOURS.map((h) => <option key={h} value={h}>{hourLabel(h)}</option>)}
                </select>
                <span className="block text-[0.8125rem] text-ink-soft">{tt('Raat 9 se subah 8 baje tak koi sandesh nahi jaata.')}</span>
              </label>
            </>
          )}
          <Button icon={Volume2} className="w-full" disabled={!changed}
            onClick={() => void readBack({ channel, language, remind_hour: hour })}>
            {tt('Padh kar sunaiye')}
          </Button>
        </>
      )}

      {note && <p className="rounded-xl bg-in-soft px-3 py-2 text-[0.9375rem] font-medium text-in">{note}</p>}
      <ErrorNote>{error}</ErrorNote>
    </Card>
  )
}
