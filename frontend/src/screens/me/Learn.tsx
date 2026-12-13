// "Seekhiye" and "Naya kya hai" (help): short spoken lessons with a picture and example numbers
// (haan, interest, approval, QR, the seal, the books check), and what changed in this update. Each
// step is said aloud; she moves on with "Aage" or hears it again. Lines come from the server's
// phrase files in her language.
import {
  BookOpen,
  ChevronRight,
  CircleCheck,
  Fingerprint,
  Percent,
  QrCode,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  Stamp,
  Volume2,
  type LucideIcon,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import { PhoneFrame } from '../../components/PhoneFrame'
import { EmptyState, ErrorState, LoadingState } from '../../components/States'
import { Button, Card } from '../../components/ui'
import * as help from '../../store/help'
import type { HelpIndex, Lesson, Line, Me, WhatsNew as WhatsNewOut } from '../../store/types'
import { shown } from '../../store/types'
import { say } from '../../voice/readback'
import type { Speaker } from '../../voice/types'
import { t as tt } from '../../i18n'

const PICTURES: Record<string, LucideIcon> = {
  'circle-check': CircleCheck,
  percent: Percent,
  fingerprint: Fingerprint,
  'qr-code': QrCode,
  stamp: Stamp,
  'shield-check': ShieldCheck,
}

function LessonPlayer({ lesson, speaker, onClose }: { lesson: Lesson; speaker: Speaker; onClose: () => void }) {
  const [step, setStep] = useState(0)
  const Picture = PICTURES[lesson.picture] ?? BookOpen
  const line: Line = lesson.steps[step] ?? lesson.title

  useEffect(() => {
    speaker.cancel()
    void speaker.speak(step === 0 ? { speak: `${lesson.title.speak} ${line.speak}`, show: line.show } : line)
  }, [step, lesson, line, speaker])

  const last = step >= lesson.steps.length - 1
  return (
    <Card className="space-y-4 border-primary/35">
      <div className="flex items-center gap-3">
        <span className="flex size-14 shrink-0 items-center justify-center rounded-2xl bg-sage text-primary">
          <Picture className="size-8" aria-hidden />
        </span>
        <div className="min-w-0">
          <p className="text-[0.875rem] text-ink-soft">{tt('Seekhiye ·')} {step + 1} / {lesson.steps.length}</p>
          <h2 className="text-[1.25rem] font-semibold text-ink">{lesson.title.show}</h2>
        </div>
      </div>
      <p className="text-[1.125rem] leading-relaxed text-ink">{line.show}</p>
      <div className="flex gap-2.5">
        <Button kind="ghost" icon={RotateCcw} onClick={() => { speaker.cancel(); void speaker.speak(line) }}>{tt('Phir se')}</Button>
        {last
          ? <Button className="flex-1" onClick={onClose}>{tt('Samajh gayi')}</Button>
          : <Button className="flex-1" icon={ChevronRight} onClick={() => setStep(step + 1)}>{tt('Aage')}</Button>}
      </div>
    </Card>
  )
}

export function Learn({ me, speaker, onBack }: { me: Me; speaker: Speaker; onBack: () => void }) {
  const [list, setList] = useState<HelpIndex | null>(null)
  const [open, setOpen] = useState<Lesson | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [version, setVersion] = useState(0)

  useEffect(() => {
    let alive = true
    help.index().then((i) => { if (alive) setList(i) }, (e) => { if (alive) setError(shown(e)) })
    return () => { alive = false }
  }, [version])

  async function play(topic: string) {
    setError(null)
    try {
      setOpen(await help.lesson(topic))
    } catch (err) {
      setError(shown(err))
    }
  }

  return (
    <PhoneFrame title={tt('Seekhiye')} who={me.name} online={null} speaker={speaker} help={say('route_to_help')}
      sayOnOpen={false} onBack={onBack}>
      {!list && !error && <LoadingState label={tt('Paath aa rahe hain…')} />}
      {!list && error && <ErrorState message={error} onRetry={() => { setError(null); setVersion((v) => v + 1) }} />}
      {open && <LessonPlayer lesson={open} speaker={speaker} onClose={() => { speaker.cancel(); setOpen(null) }} />}
      {list && !open && (
        <ul className="space-y-2.5">
          {list.lessons.map((l) => {
            const Picture = PICTURES[l.picture] ?? BookOpen
            return (
              <li key={l.topic}>
                <button type="button" onClick={() => void play(l.topic)}
                  className="flex min-h-[4rem] w-full items-center gap-3.5 rounded-2xl border border-line bg-surface px-4 py-3 text-left shadow-[var(--shadow-card)] transition hover:border-primary/40 hover:bg-sage/25">
                  <span className="flex size-11 shrink-0 items-center justify-center rounded-xl bg-sage text-primary">
                    <Picture className="size-6" aria-hidden />
                  </span>
                  <span className="min-w-0 flex-1 text-[1.0625rem] font-semibold text-ink">{l.title.show}</span>
                  <Volume2 className="size-5 shrink-0 text-ink-soft" aria-hidden />
                </button>
              </li>
            )
          })}
        </ul>
      )}
    </PhoneFrame>
  )
}

export function WhatsNew({ me, speaker, onBack }: { me: Me; speaker: Speaker; onBack: () => void }) {
  const [notes, setNotes] = useState<WhatsNewOut | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let alive = true
    // Everything she has not heard; if she heard it all, the notes again (she opened this on purpose).
    help.whatsNew().then(async (n) => (n.notes.length ? n : help.whatsNew(true))).then((n) => {
      if (!alive) return
      setNotes(n)
      if (n.notes.length) {
        speaker.cancel()
        void speaker.speak({ speak: n.notes.map((x) => x.line.speak).join(' '), show: n.notes.map((x) => x.line.show).join(' ') })
        help.markSeen(n.version)
      }
    }, (e) => { if (alive) setError(shown(e)) })
    return () => { alive = false }
  }, [speaker])

  return (
    <PhoneFrame title={tt('Naya kya hai')} who={me.name} online={null} speaker={speaker} help={say('route_to_help')}
      sayOnOpen={false} onBack={onBack}>
      {!notes && !error && <LoadingState label={tt('Naya kya hai, dekh rahe hain…')} />}
      {error && <ErrorState message={error} />}
      {notes && notes.notes.length === 0 && <EmptyState icon={Sparkles} title={tt('Kuch naya nahi')} message="Is baar koi nayi baat nahi." />}
      {notes?.notes.map((n) => (
        <Card key={n.version} className="space-y-2">
          <div className="flex items-center justify-between gap-2">
            <p className="text-[0.875rem] text-ink-soft">{n.version}</p>
            <Button kind="ghost" icon={Volume2} className="min-h-10 px-3" ariaLabel={n.line.speak}
              onClick={() => { speaker.cancel(); void speaker.speak(n.line) }}>
              {tt('Suniye')}
            </Button>
          </div>
          <p className="text-[1.0625rem] leading-relaxed text-ink">{n.line.show}</p>
        </Card>
      ))}
    </PhoneFrame>
  )
}
