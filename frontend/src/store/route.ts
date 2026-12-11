// Her voice home: which screen her sentence asks for. Online the server asks Gemini (only the
// sentence goes, and only a place comes back); with no internet, or when the server cannot tell,
// the phone decides by itself: keyword rules, then its own small model (store/intentModel) if she
// downloaded it. An amount she said is heard by our own parser, for the screen to show; the server
// reads it back and nothing counts before her "haan".
import { call } from '../api/client'
import { ApiError } from '../api/errors'
import { chooseOffline, type Place } from '../flow/route'
import { MAX_CASH, oneAmount } from '../voice/parse/intents'
import { modelIfLoaded, type IntentModel } from './intentModel'

export type DecidedBy = 'gemini' | 'model' | 'rules'

export interface Decision {
  place: Place | null
  by: DecidedBy | null
  /** The one amount our parser heard ("paanch hazaar"), for a loan request's form; else null. */
  amount: number | null
  /** False when the server could not be reached (the phone decided by itself). */
  online: boolean
}

export interface Deciders {
  server: (text: string, places: Place[]) => Promise<Place | null>
  model: () => Promise<IntentModel> | null
  online: () => boolean
}

async function askServer(text: string, places: Place[]): Promise<Place | null> {
  const answer = await call('post', '/voice/route', { body: { text, places } })
  return (answer.place as Place | null) ?? null
}

const real: Deciders = {
  server: askServer,
  model: modelIfLoaded,
  online: () => typeof navigator === 'undefined' || navigator.onLine !== false,
}

export async function decide(text: string, places: Place[], deciders: Deciders = real): Promise<Decision> {
  const said = text.trim()
  const amountOf = (place: Place | null) => (place === 'loan_request' ? oneAmount(said, MAX_CASH) : null)
  if (!said) return { place: null, by: null, amount: null, online: deciders.online() }
  let online = deciders.online()
  if (online) {
    try {
      const place = await deciders.server(said, places)
      if (place && places.includes(place)) return { place, by: 'gemini', amount: amountOf(place), online }
    } catch (err) {
      if (err instanceof ApiError && err.status === 0) online = false
      // any other answer (the key not set, a failure): the phone decides by itself below
    }
  }
  let vector: Float32Array | null = null
  const model = deciders.model()
  let examples: IntentModel['examples'] = []
  if (model) {
    try {
      const m = await model
      vector = await m.embed(said)
      examples = m.examples
    } catch {
      vector = null                 // a model that failed to load: the keyword rules still answer
    }
  }
  const chosen = chooseOffline(said, vector, examples, places)
  return { place: chosen?.place ?? null, by: chosen?.by ?? null, amount: amountOf(chosen?.place ?? null), online }
}
