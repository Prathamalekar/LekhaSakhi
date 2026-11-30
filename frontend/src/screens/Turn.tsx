import type { Member, Phrases } from '../api/types'
import { AmountCard } from '../components/AmountCard'
import { Keypad } from '../components/Keypad'
import { MicButton } from '../components/MicButton'
import { SpokenLine } from '../components/SpokenLine'
import { TryWithoutMic } from '../components/TryWithoutMic'
import { Button } from '../components/ui'
import type { Outcome } from '../flow/states'
import { useTurn } from '../flow/useMeetingFlow'
import type { Listener, Speaker } from '../voice/types'

/** One member's turn: ask, listen, read back, "haan", saved. */
export function Turn({ meetingId, member, phrases, listener, speaker, usualSavings, demoHelper, onFinish }: {
  meetingId: number
  member: Member
  phrases: Phrases
  listener: Listener | null
  speaker: Speaker
  usualSavings: number
  demoHelper: boolean
  onFinish: (outcome: Outcome) => void
}) {
  const { state, dispatch, interim } = useTurn({ meetingId, member, phrases, listener, speaker, onFinish })
  const busy = state.status === 'speaking' || state.status === 'thinking'
  const yesNo = state.expect === 'yes_no' && state.mode !== 'keypad'
  const showPending = state.pending && (state.mode === 'readback' || state.mode === 'which_field' || state.mode === 'correct_amount')

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-5 p-6">
      <header className="flex items-center justify-between">
        <div>
          <h1 className="text-4xl font-bold">{member.name_roman}</h1>
          <p lang="hi" className="text-xl text-stone-500">{member.name_devanagari}</p>
        </div>
        <Button kind="ghost" onClick={() => dispatch({ type: 'CANCEL' })}>← Wapas</Button>
      </header>

      <SpokenLine line={state.line} speaking={state.status === 'speaking'} />

      {state.error && <p className="rounded-2xl bg-rose-100 p-4 text-lg text-rose-900">{state.error}</p>}

      {showPending && state.pending && <AmountCard tx={state.pending} />}

      {state.mode !== 'keypad' && state.mode !== 'done' && (
        <div className="flex flex-col items-center gap-3">
          <MicButton status={state.status} disabled={!listener} onClick={() => dispatch({ type: 'LISTEN_AGAIN' })} />
          {(interim || state.heard) && (
            <p className="text-center text-xl text-stone-700">Suna: <span lang="hi" className="font-semibold">“{interim || state.heard}”</span></p>
          )}
        </div>
      )}

      {yesNo && (
        <div className="grid grid-cols-2 gap-3">
          <Button kind="yes" className="py-5 text-2xl" disabled={state.status === 'thinking'} onClick={() => dispatch({ type: 'TAP_YES' })}>Haan ✓</Button>
          <Button kind="no" className="py-5 text-2xl" disabled={state.status === 'thinking'} onClick={() => dispatch({ type: 'TAP_NO' })}>Nahi ✗</Button>
        </div>
      )}

      {state.mode === 'which_field' && (
        <div className="grid grid-cols-3 gap-3">
          {(['savings', 'repayment', 'fine'] as const).map((f) => (
            <Button key={f} kind="secondary" disabled={busy} onClick={() => dispatch({ type: 'TAP_FIELD', field: f })}>
              {{ savings: 'Bachat', repayment: 'Kisht', fine: 'Jurmana' }[f]}
            </Button>
          ))}
        </div>
      )}

      {state.mode === 'keypad' && (
        <Keypad usualSavings={usualSavings} disabled={state.status === 'thinking'}
          onSubmit={(amounts) => dispatch({ type: 'KEYPAD_SUBMIT', amounts })} />
      )}

      {(demoHelper || !listener) && state.mode !== 'done' && (
        <TryWithoutMic expect={state.mode === 'keypad' ? 'amounts' : state.expect} disabled={busy}
          onSend={(text) => dispatch({ type: 'TYPED', text })} />
      )}

      <div className="flex flex-wrap justify-center gap-3 pt-2">
        {state.mode !== 'keypad' && state.mode !== 'done' && (
          <Button kind="secondary" disabled={busy} onClick={() => dispatch({ type: 'OPEN_KEYPAD' })}>⌨️ Keypad</Button>
        )}
        {state.mode === 'keypad' && listener && (
          <Button kind="secondary" disabled={busy} onClick={() => dispatch({ type: 'LISTEN_AGAIN' })}>🎤 Phir se boliye</Button>
        )}
        {state.mode !== 'done' && (
          <Button kind="ghost" onClick={() => dispatch({ type: 'SKIP' })}>Baad mein (dobara dekhein)</Button>
        )}
      </div>
    </div>
  )
}
