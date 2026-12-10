import { ArrowLeft, Check, Clock, Keyboard, Mic, X } from 'lucide-react'
import type { Id, Member, Phrases } from '../../store/types'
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
import type { Listener, Speaker } from '../../voice/types'

/** One member's turn: ask, listen, read back, "haan", saved. */
export function Turn({ groupName, meetingId, member, phrases, listener, speaker, usualSavings, demoHelper, onFinish, today }: {
  groupName: string
  meetingId: Id
  member: Member
  phrases: Phrases
  listener: Listener | null
  speaker: Speaker
  usualSavings: number
  demoHelper: boolean
  onFinish: (outcome: Outcome) => void
  today?: { savings: number; repayment: number; fine: number }   // already confirmed in this meeting
}) {
  const paidToday = today && today.savings + today.repayment + today.fine > 0
  const { state, dispatch, interim } = useTurn({ meetingId, member, phrases, listener, speaker, calls: meetingStore, onFinish })
  const busy = state.status === 'speaking' || state.status === 'thinking'
  const yesNo = state.expect === 'yes_no' && state.mode !== 'keypad'
  const showPending = state.pending && (state.mode === 'readback' || state.mode === 'which_field' || state.mode === 'correct_amount')

  return (
    <AppShell groupName={groupName}>
      <div className="flex items-center gap-4 animate-fade-up">
        <Avatar name={member.name_roman} size="lg" />
        <div className="min-w-0 flex-1">
          <h1 className="truncate text-3xl font-bold sm:text-4xl">{member.name_roman}</h1>
          <p className="text-stone-500">
            {member.name_devanagari !== member.name_roman && <span lang="hi" className="mr-2">{member.name_devanagari}</span>}
            Bachat {rupees(member.savings_total)}{member.loan_principal > 0 && ` · Loan ${rupees(member.loan_principal)}`}
          </p>
        </div>
        <Button kind="ghost" icon={ArrowLeft} onClick={() => dispatch({ type: 'CANCEL' })}>Wapas</Button>
      </div>

      {paidToday && (
        <p className="rounded-2xl bg-emerald-50 p-3 text-emerald-900 ring-1 ring-emerald-200">
          Aaj pehle se jama: bachat {rupees(today!.savings)}{today!.repayment ? `, kisht ${rupees(today!.repayment)}` : ''}{today!.fine ? `, jurmana ${rupees(today!.fine)}` : ''}.
          Yeh nayi rakam usme judegi.
        </p>
      )}
      <StepTracker mode={state.mode} hasPending={Boolean(state.pending)} />

      <SpokenLine line={state.line} speaking={state.status === 'speaking'} />
      <ErrorNote>{state.error}</ErrorNote>

      <div className={`grid gap-5 ${showPending ? 'lg:grid-cols-2 lg:items-center' : ''}`}>
        {showPending && state.pending && <AmountCard tx={state.pending} />}

        {state.mode !== 'keypad' && state.mode !== 'done' && (
          <div className="flex flex-col items-center gap-3">
            <MicButton status={state.status} disabled={!listener} onClick={() => dispatch({ type: 'LISTEN_AGAIN' })} />
            {(interim || state.heard) && (
              <p className="animate-fade-up rounded-2xl bg-white px-4 py-2 text-center text-xl text-stone-700 shadow-sm ring-1 ring-stone-200">
                Suna: <span lang="hi" className="font-semibold">“{interim || state.heard}”</span>
              </p>
            )}
          </div>
        )}
      </div>

      {state.mode === 'done' && (
        <div className="flex animate-pop flex-col items-center gap-3 py-4 text-emerald-700">
          <span className="flex size-24 items-center justify-center rounded-full bg-emerald-100"><Check className="size-14" aria-hidden /></span>
          <p className="text-2xl font-bold">Darj ho gaya</p>
        </div>
      )}

      {yesNo && (
        <div className="grid grid-cols-2 gap-3 animate-fade-up">
          <Button kind="yes" icon={Check} className="py-6 text-2xl" disabled={state.status === 'thinking'} onClick={() => dispatch({ type: 'TAP_YES' })}>Haan</Button>
          <Button kind="no" icon={X} className="py-6 text-2xl" disabled={state.status === 'thinking'} onClick={() => dispatch({ type: 'TAP_NO' })}>Nahi</Button>
        </div>
      )}

      {state.mode === 'which_field' && (
        <div className="grid grid-cols-3 gap-3 animate-fade-up">
          {(['savings', 'repayment', 'fine'] as const).map((f) => (
            <Button key={f} kind="secondary" className="py-5" disabled={busy} onClick={() => dispatch({ type: 'TAP_FIELD', field: f })}>
              {{ savings: 'Bachat', repayment: 'Kisht', fine: 'Jurmana' }[f]}
            </Button>
          ))}
        </div>
      )}

      {state.mode === 'keypad' && (
        <Keypad usualSavings={usualSavings} hasLoan={member.loan_principal > 0} disabled={state.status === 'thinking'}
          onSubmit={(amounts) => dispatch({ type: 'KEYPAD_SUBMIT', amounts })} />
      )}

      {(demoHelper || !listener) && state.mode !== 'done' && (
        <TryWithoutMic expect={state.mode === 'keypad' ? 'amounts' : state.expect} disabled={busy}
          onSend={(text) => dispatch({ type: 'TYPED', text })} />
      )}

      {state.mode !== 'done' && (
        <div className="flex flex-wrap justify-center gap-2 pt-1">
          {state.mode !== 'keypad'
            ? <Button kind="secondary" icon={Keyboard} disabled={busy} onClick={() => dispatch({ type: 'OPEN_KEYPAD' })}>Keypad</Button>
            : listener && <Button kind="secondary" icon={Mic} disabled={busy} onClick={() => dispatch({ type: 'LISTEN_AGAIN' })}>Phir se boliye</Button>}
          <Button kind="ghost" icon={Clock} onClick={() => dispatch({ type: 'SKIP' })}>Baad mein</Button>
        </div>
      )}
    </AppShell>
  )
}
