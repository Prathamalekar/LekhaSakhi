// Attendance (section 5): big photo tiles readable from arm's length, tap to mark present.
import { ArrowRight, Check, UserCheck } from 'lucide-react'
import { useState } from 'react'
import { AppShell, PageTitle } from '../../components/AppShell'
import { Avatar } from '../../components/Avatar'
import { SpokenLine } from '../../components/SpokenLine'
import { Button } from '../../components/ui'
import { VoiceAsk } from '../../components/VoiceAsk'
import { attendanceHeard } from '../../flow/voiceMeeting'
import type { Id, Line, Member } from '../../store/types'
import { countLine, say } from '../../voice/readback'
import { personOf } from '../../voice/parse/names'
import type { Listener, Speaker } from '../../voice/types'
import { HaanCard } from '../me/HaanCard'
import { t as tt } from '../../i18n'

/** Sakhi asks "kaun kaun aayi hain?" and marks who was named ("sab aayi hain, sirf Geeta nahi"); she
 *  hears the count and who is missing, and "haan" saves it. Tapping a name works too. */
export function Attendance({ groupName, members, initial, line, busy, onDone, onBack, speaker, listener, said, onSaid }: {
  groupName: string
  members: Member[]
  initial: Id[]
  line: Line | null
  busy: boolean
  onDone: (presentIds: Id[]) => void
  onBack: () => void
  speaker?: Speaker
  listener?: Listener | null
  /** What she told Sakhi ("Geeta aur Rekha nahi aayi"): read at once, then her "haan". */
  said?: string
  /** Called once her sentence is used, so the screen opened again later does not read it again. */
  onSaid?: () => void
}) {
  const [fromSakhi, setFromSakhi] = useState(said)
  const [present, setPresent] = useState<Set<Id>>(new Set(initial))
  const [check, setCheck] = useState<Line | null>(null)
  const people = members.map((m) => personOf(m))

  function heard(texts: string[]): Line | null {
    setFromSakhi(undefined)          // her sentence is read once: after "haan" the step starts fresh
    onSaid?.()
    const got = texts.map((t) => attendanceHeard(t, people)).find(Boolean)
    if (!got) {         // no name of this group: say who is in it, never mark someone she did not name
      const names = { speak: members.map((m) => m.name_devanagari || m.name_roman).join(', '), show: members.map((m) => m.name_roman).join(', ') }
      return members.length ? say('vm_attendance_unknown', { names }) : say('vm_not_heard')
    }
    setPresent(new Set(got.present))
    const missing = members.filter((m) => !got.present.includes(m.id))
    const names = { speak: missing.map((m) => m.name_devanagari || m.name_roman).join(', '), show: missing.map((m) => m.name_roman).join(', ') }
    setCheck(missing.length ? say('vm_attendance_some', { count: countLine(got.present.length), names })
      : say('vm_attendance_all', { count: countLine(got.present.length) }))
    return null
  }
  const toggle = (id: Id) => {
    const next = new Set(present)
    if (next.has(id)) next.delete(id)
    else next.add(id)
    setPresent(next)
  }

  return (
    <AppShell
      groupName={groupName}
      meetingBar={{
        back: { label: tt('Wapas'), onClick: onBack },
        next: {
          label: tt('Aage ({0})', present.size),
          icon: ArrowRight,
          disabled: !present.size || busy,
          onClick: () => onDone([...present]),
        },
      }}
    >
      <PageTitle
        title={tt('Haazri')}
        subtitle={tt('Aayi hain: {0} / {1}', present.size, members.length)}
        actions={
          <Button kind="secondary" icon={UserCheck} onClick={() => setPresent(new Set(members.map((m) => m.id)))}>
            {tt('Sab aayi hain')}
          </Button>
        }
      />

      {speaker ? (
        check ? (
          <HaanCard key={check.show} line={check} speaker={speaker} listener={listener ?? null}
            onAnswer={async ({ decision }) => { if (decision === 'yes') onDone([...present]); else setCheck(null) }} />
        ) : (
          <VoiceAsk prompt={say('vm_attendance_ask')} speaker={speaker} listener={listener ?? null} onHeard={heard} autoStart said={fromSakhi} />
        )
      ) : (
        <SpokenLine line={line} speaking={false} />
      )}

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {members.map((m) => {
          const on = present.has(m.id)
          return (
            <button
              key={m.id}
              type="button"
              onClick={() => toggle(m.id)}
              aria-pressed={on}
              className={`flex min-h-[5.5rem] animate-pop items-center gap-3.5 rounded-[1.125rem] border-2 p-4 text-left shadow-[var(--shadow-card)] transition duration-150 active:scale-[0.99] ${
                on
                  ? 'border-in bg-in-soft/65'
                  : 'border-line bg-surface hover:border-primary/40'
              }`}
            >
              <Avatar name={m.name_roman} size="lg" />
              <span className="min-w-0 flex-1">
                <span className="block truncate text-[1.25rem] font-semibold text-ink">{m.name_roman}</span>
                {m.name_devanagari !== m.name_roman && (
                  <span lang="hi" className="block truncate text-[1rem] text-ink-soft">{m.name_devanagari}</span>
                )}
              </span>
              <span
                className={`flex size-9 shrink-0 items-center justify-center rounded-full transition ${
                  on ? 'bg-in text-surface' : 'border border-line bg-ivory text-transparent'
                }`}
              >
                <Check className="size-5" aria-hidden />
              </span>
            </button>
          )
        })}
      </div>
    </AppShell>
  )
}
