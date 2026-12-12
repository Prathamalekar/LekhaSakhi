// Section 8.3: proposals and signatures, on her phone and on the group phone.
// In the browser a signature is a WebAuthn passkey (api/passkey). On Android the native Passkeys
// plugin replaces it in A5; signing offline by QR comes with it.
import { call } from '../api/client'
import { createPasskey, PasskeyError, passkeysAvailable as inBrowser, signWithPasskey } from '../api/passkey'
import { createPasskeyNative, PasskeyCancelled, refusal, signWithPasskeyNative } from '../native/passkeys'
import { onAndroid } from '../native/platform'
import type { Id, Involved, Json, Line, OfficeBearers, Proposal, ProposalStatusOut, Role } from '../api/types'

/** The proposals she is asked to sign, or consent to, or that she asked for. */
export function mine(): Promise<Involved[]> {
  return call('get', '/proposals/mine')
}

/** The proposals of the group, or of one meeting. */
export function list(meetingId?: Id | null): Promise<Proposal[]> {
  return call('get', '/proposals', { query: meetingId ? { meeting_id: meetingId } : {} })
}

export function proposal(id: Id): Promise<Proposal> {
  return call('get', '/proposals/{proposal_id}', { path: { proposal_id: id } })
}

export function status(id: Id): Promise<ProposalStatusOut> {
  return call('get', '/proposals/{proposal_id}/status', { path: { proposal_id: id } })
}

/** "kyun?": why it is where it is, in one spoken line. */
export function why(id: Id): Promise<Line> {
  return call('get', '/proposals/{proposal_id}/why', { path: { proposal_id: id } })
}

/** On Android the app's own Passkeys plugin (Credential Manager, D3); in the browser, WebAuthn. */
function native(run: (options: Json) => Promise<Json>): (options: Json) => Promise<Json> {
  return async (options) => {
    try {
      return await run(options)
    } catch (err) {
      if (err instanceof PasskeyCancelled) throw new PasskeyError('Angootha nahi laga, ya samay nikal gaya. Dobara dabaiye.')
      if (refusal(err) === 'already_here') throw new PasskeyError('Yeh phone pehle se juda hai.')
      if (refusal(err) === 'not_here') throw new PasskeyError('Is phone par inka angootha nahi juda. Pehle phone jodiye.')
      throw new PasskeyError('Angootha nahi chal paaya. Dobara koshish kijiye.')
    }
  }
}
const signNow = (options: Json) => (onAndroid() ? native(signWithPasskeyNative) : signWithPasskey)(options)
const createNow = (options: Json) => (onAndroid() ? native(createPasskeyNative) : createPasskey)(options)

/** Her fingerprint on this phone signs the proposal's hash (her passkey). */
export async function sign(proposalId: Id, personId: Id, decision: 'approve' | 'reject' = 'approve', reason = ''): Promise<Proposal> {
  const options = await call('post', '/proposals/{proposal_id}/signatures/options', {
    path: { proposal_id: proposalId }, body: { person_id: personId },
  }) as Json
  const credential = await signNow(options)
  return call('post', '/proposals/{proposal_id}/signatures', {
    path: { proposal_id: proposalId }, body: { credential, decision, reason },
  })
}

/** Her own "haan" to a request made for her (a loan, a withdrawal). */
export function consent(id: Id, said: string): Promise<Proposal> {
  return call('post', '/proposals/{proposal_id}/consent', { path: { proposal_id: id }, body: { said } })
}

export function cancel(id: Id): Promise<Proposal> {
  return call('post', '/proposals/{proposal_id}/cancel', { path: { proposal_id: id } })
}

/** An approved proposal whose money could not move at once: try it again. */
export function retry(id: Id): Promise<Proposal> {
  return call('post', '/proposals/{proposal_id}/execute', { path: { proposal_id: id } })
}

export function pause(reason: string): Promise<Proposal> {
  return call('post', '/money/pause', { body: { reason } })
}

export function resume(): Promise<Proposal> {
  return call('post', '/money/resume')
}

// ---- Office bearers and their passkeys
export function officeBearers(): Promise<OfficeBearers> {
  return call('get', '/office-bearers')
}

/** Before anyone has a passkey the posts are set directly; after, it is a proposal. */
export function setOfficeBearers(posts: Record<Role, Id>, resolution = ''): Promise<OfficeBearers> {
  return call('put', '/office-bearers', { body: { ...posts, resolution } })
}

export function proposeOfficeBearers(posts: Record<Role, Id>, resolution = ''): Promise<Proposal> {
  return call('post', '/office-bearers/proposals', { body: { ...posts, resolution } })
}

export async function passkeyOptions(personId: Id): Promise<Json> {
  return await call('post', '/people/{person_id}/passkeys/options', { path: { person_id: personId } }) as Json
}

export function addPasskey(personId: Id, credential: Json, deviceLabel = ''): Promise<Line> {
  return call('post', '/people/{person_id}/passkeys', { path: { person_id: personId }, body: { credential, device_label: deviceLabel } })
}

export { PasskeyError }

/** Whether this phone or browser can make and use her passkey. */
export const passkeysAvailable = (): boolean => onAndroid() || inBrowser()

/** Her fingerprint becomes her signature on this device: a new passkey, kept by the server. */
export async function registerPasskey(personId: Id, deviceLabel = ''): Promise<Line> {
  const credential = await createNow(await passkeyOptions(personId))
  return addPasskey(personId, credential, deviceLabel)
}
