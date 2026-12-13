// One member's turn (section 5 & section 6): her photo, StepTracker at top, her dues spoken,
// task mic (centre mic disabled while Turn listens), read-back with highlighted field during fix,
// Keypad with "Mic se phir boliye", and Haan confirmation.
import { Check, Clock, Keyboard, Mic, Pencil, X } from 'lucide-react'
import { AmountCard } from '../../components/AmountCard'
import { AppShell } from '../../components/AppShell'
import { Avatar } from '../../components/Avatar'
import { Keypad } from '../../components/Keypad'
import { MicButton } from '../../components/MicButton'
import { SpokenLine } from '../../components/SpokenLine'
import { StepTracker } from '../../components/StepTracker'
import { TryWithoutMic } from '../../components/TryWithoutMic'
import { Button, ErrorNote, rupees } from '../../components/ui'
import type { Outcome } from '../../flow/states'
import { useTurn } from '../../flow/useMeetingFlow'
import * as meetingStore from '../../store/meeting'
import type { Id, Member, Phrases } from '../../store/types'
import type { Listener, Speaker } from '../../voice/types'
import { t as tt } from '../../i18n'

export function Turn({
  groupName,
  meetingId,
  member,
  phrases,
  listener,
  speaker,
  usualSavings,
  demoHelper,
  onFinish,
  today,
}: {
  groupName: string
  meetingId: Id
  member: Member
  phrases: Phrases
  listener: Listener | null
  speaker: Speaker
  usualSavings: number
  demoHelper: boolean
  onFinish: (outcome: Outcome) => void
  today?: { savings: number; repayment: number; fine: number }
}) {
  const paidToday = today && today.savings + today.repayment + today.fine > 0
  const { state, dispatch, interim } = useTurn({ meetingId, member, phrases, listener, speaker, calls: meetingStore, onFinish })
  const busy = state.status === 'speaking' || state.status === 'thinking'
  const yesNo = state.expect === 'yes_no' && state.mode !== 'keypad'
  const showPending = state.pending && (state.mode === 'readback' || state.mode === 'which_field' || state.mode === 'correct_amount')

  return (
    <AppShell
      groupName={groupName}
      meetingBar={{
        back: { label: tt('Wapas'), onClick: () => dispatch({ type: 'CANCEL' }) },
        next:
          state.mode !== 'done'
            ? {
                label: tt('Baad mein'),
                icon: Clock,
                onClick: () => dispatch({ type: 'SKIP' }),
              }
            : undefined,
      }}
    >
      {/* Progress tracker stays at the top */}
      <StepTracker mode={state.mode} hasPending={Boolean(state.pending)} />

      {/* Member header */}
      <div className="flex items-center gap-4 rounded-[1.125rem] border border-line bg-surface p-4 shadow-[var(--shadow-card)] animate-fade-up">
        <Avatar name={member.name_roman} size="lg" />
        <div className="min-w-0 flex-1">
          <h1 className="truncate text-[1.75rem] font-bold leading-tight text-ink sm:text-[2rem]">
            {member.name_roman}
          </h1>
          <p className="mt-0.5 text-[1rem] text-ink-soft">
            {member.name_devanagari !== member.name_roman && (
              <span lang="hi" className="mr-2 font-medium text-ink">{member.name_devanagari}</span>
            )}
            {tt('Bachat')} <b className="tabular-nums text-ink">{rupees(member.savings_total)}</b>
            {member.loan_principal > 0 && (
              <> {tt('· Loan')} <b className="tabular-nums text-ink">{rupees(member.loan_principal)}</b></>
            )}
          </p>
        </div>
      </div>

      {paidToday && (
        <p className="rounded-2xl border border-in/30 bg-in-soft p-3.5 text-[1rem] font-medium text-in">
          {tt('Aaj pehle se jama: bachat')} {rupees(today!.savings)}
          {today!.repayment ? tt(', kisht {0}', rupees(today!.repayment)) : ''}
          {today!.fine ? tt(', jurmana {0}', rupees(today!.fine)) : ''}{tt('. Yeh nayi rakam usme judegi.')}
        </p>
      )}

      <SpokenLine line={state.line} speaking={state.status === 'speaking'} />
      <ErrorNote>{state.error}</ErrorNote>

      <div className={`grid gap-5 ${showPending ? 'lg:grid-cols-2 lg:items-start' : ''}`}>
        {showPending && state.pending && (
          <AmountCard tx={state.pending} highlightField={state.mode === 'correct_amount' ? state.field : null} />
        )}

        {state.mode !== 'keypad' && state.mode !== 'done' && (
          <div className="flex flex-col items-center gap-3 rounded-[1.125rem] border border-line bg-surface p-5 shadow-[var(--shadow-card)]">
            <MicButton
              status={state.status}
              disabled={!listener}
              prompt={
                state.mode === 'readback' || state.mode === 'confirm_guess'
                  ? tt('“Haan” ya “Nahi” boliye')
                  : state.mode === 'which_field'
                    ? tt('Boliye: Bachat, Kisht, ya Jurmana')
                    : state.mode === 'correct_amount'
                      ? tt('Sahi rakam boliye')
                      : tt('Boliye: kitna jama kiya')
              }
              onClick={() => dispatch({ type: 'LISTEN_AGAIN' })}
            />
            {(interim || state.heard) && (
              <div className="w-full animate-fade-up rounded-2xl border border-line bg-ivory px-4 py-3 text-center">
                <span className="block text-[0.8125rem] font-semibold uppercase tracking-wide text-ink-soft">{tt('Maine suna')}</span>
                <p lang="hi" className="mt-0.5 text-[1.25rem] font-semibold text-ink">“{interim || state.heard}”</p>
              </div>
            )}
          </div>
        )}
      </div>

      {state.mode === 'done' && (
        <div className="flex animate-pop flex-col items-center gap-3 rounded-[1.25rem] border-2 border-in bg-in-soft py-8 text-center text-in">
          <span className="flex size-20 items-center justify-center rounded-full bg-in text-surface">
            <Check className="size-12" aria-hidden />
          </span>
          <p className="text-[1.75rem] font-bold">{tt('Jud gaya · Darj ho gaya')}</p>
          {state.pending && (
            <p className="text-[1.5rem] font-bold tabular-nums text-ink">{rupees(state.pending.total)}</p>
          )}
        </div>
      )}

      {yesNo && (
        <div className="grid grid-cols-2 gap-3 animate-fade-up">
          <Button
            kind="yes"
            icon={Check}
            className="min-h-[4rem] text-[1.375rem]"
            disabled={state.status === 'thinking'}
            onClick={() => dispatch({ type: 'TAP_YES' })}
          >
            {tt('Haan')}
          </Button>
          <Button
            kind={state.mode === 'readback' ? 'secondary' : 'no'}
            icon={state.mode === 'readback' ? Pencil : X}
            className="min-h-[4rem] text-[1.375rem]"
            disabled={state.status === 'thinking'}
            onClick={() => dispatch({ type: 'TAP_NO' })}
          >
            {state.mode === 'readback' ? tt('Badliye') : tt('Nahi')}
          </Button>
        </div>
      )}

      {state.mode === 'which_field' && (
        <div className="grid grid-cols-3 gap-3 animate-fade-up">
          {(['savings', 'repayment', 'fine'] as const).map((f) => (
            <Button
              key={f}
              kind="secondary"
              className="min-h-[3.75rem] text-[1.125rem]"
              disabled={busy}
              onClick={() => dispatch({ type: 'TAP_FIELD', field: f })}
            >
              {tt({ savings: 'Bachat', repayment: 'Kisht', fine: 'Jurmana' }[f])}
            </Button>
          ))}
        </div>
      )}

      {state.mode === 'keypad' && (
        <Keypad
          usualSavings={usualSavings}
          hasLoan={member.loan_principal > 0}
          disabled={state.status === 'thinking'}
          onSubmit={(amounts) => dispatch({ type: 'KEYPAD_SUBMIT', amounts })}
          onBackToMic={listener ? () => dispatch({ type: 'LISTEN_AGAIN' }) : undefined}
        />
      )}

      {(demoHelper || !listener) && state.mode !== 'done' && (
        <TryWithoutMic
          expect={state.mode === 'keypad' ? 'amounts' : state.expect}
          disabled={busy}
          onSend={(text) => dispatch({ type: 'TYPED', text })}
        />
      )}

      {state.mode !== 'done' && (
        <div className="flex flex-wrap justify-center gap-2.5 pt-1">
          {state.mode !== 'keypad' ? (
            <Button kind="secondary" icon={Keyboard} disabled={busy} onClick={() => dispatch({ type: 'OPEN_KEYPAD' })}>
              {tt('Keypad se likhiye')}
            </Button>
          ) : (
            listener && (
              <Button kind="secondary" icon={Mic} disabled={busy} onClick={() => dispatch({ type: 'LISTEN_AGAIN' })}>
                {tt('Mic se phir boliye')}
              </Button>
            )
          )}
          <Button kind="ghost" icon={Clock} onClick={() => dispatch({ type: 'SKIP' })}>{tt('Baad mein')}</Button>
        </div>
      )}
    </AppShell>
  )
}
