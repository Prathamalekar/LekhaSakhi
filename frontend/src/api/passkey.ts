// Passkeys in the browser with no library. The server's JSON options (py_webauthn's options_to_json)
// become WebAuthn calls, and the credential goes back as the JSON the server reads. The fingerprint
// itself never leaves the phone: the phone only signs the challenge, which carries the proposal's hash.

export type Json = Record<string, unknown>

interface Descriptor { id: string; type: string; transports?: string[] }

/** Bytes to base64url without padding, as WebAuthn JSON uses. */
export function toB64url(data: ArrayBuffer | Uint8Array): string {
  const bytes = data instanceof Uint8Array ? data : new Uint8Array(data)
  let text = ''
  for (const b of bytes) text += String.fromCharCode(b)
  return btoa(text).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
}

export function fromB64url(text: string): Uint8Array<ArrayBuffer> {
  const plain = text.replace(/-/g, '+').replace(/_/g, '/')
  const raw = atob(plain + '='.repeat((4 - (plain.length % 4)) % 4))
  const out = new Uint8Array(raw.length)
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i)
  return out
}

function descriptors(list: unknown): PublicKeyCredentialDescriptor[] {
  return ((list as Descriptor[] | undefined) ?? []).map((c) => ({
    id: fromB64url(c.id), type: 'public-key', transports: c.transports as AuthenticatorTransport[] | undefined,
  }))
}

/** Registration options from the server, ready for navigator.credentials.create. */
export function creationOptions(json: Json): PublicKeyCredentialCreationOptions {
  const user = json.user as { id: string; name: string; displayName: string }
  return {
    ...(json as unknown as PublicKeyCredentialCreationOptions),
    challenge: fromB64url(json.challenge as string),
    user: { ...user, id: fromB64url(user.id) },
    excludeCredentials: descriptors(json.excludeCredentials),
  }
}

/** Signing options from the server, ready for navigator.credentials.get. */
export function requestOptions(json: Json): PublicKeyCredentialRequestOptions {
  return {
    ...(json as unknown as PublicKeyCredentialRequestOptions),
    challenge: fromB64url(json.challenge as string),
    allowCredentials: descriptors(json.allowCredentials),
  }
}

type Attestation = { clientDataJSON: ArrayBuffer; attestationObject: ArrayBuffer; getTransports?: () => string[] }
type Assertion = { clientDataJSON: ArrayBuffer; authenticatorData: ArrayBuffer; signature: ArrayBuffer; userHandle: ArrayBuffer | null }
export interface CredentialLike {
  id: string
  rawId: ArrayBuffer
  type: string
  authenticatorAttachment?: string | null
  response: Attestation | Assertion
  getClientExtensionResults?: () => unknown
}

/** The browser's credential as JSON, the shape the server (py_webauthn) parses. */
export function credentialJson(cred: CredentialLike): Json {
  const base: Json = {
    id: cred.id, rawId: toB64url(cred.rawId), type: cred.type,
    clientExtensionResults: cred.getClientExtensionResults?.() ?? {},
    ...(cred.authenticatorAttachment ? { authenticatorAttachment: cred.authenticatorAttachment } : {}),
  }
  const r = cred.response
  if ('attestationObject' in r) {
    return { ...base, response: { clientDataJSON: toB64url(r.clientDataJSON), attestationObject: toB64url(r.attestationObject),
      transports: r.getTransports?.() ?? [] } }
  }
  return { ...base, response: { clientDataJSON: toB64url(r.clientDataJSON), authenticatorData: toB64url(r.authenticatorData),
    signature: toB64url(r.signature), userHandle: r.userHandle ? toB64url(r.userHandle) : null } }
}

/** Said when the phone did not sign: cancelled, timed out, or no passkey for this person here. */
export class PasskeyError extends Error {
  show: string
  constructor(show: string) {
    super(show)
    this.show = show
  }
}

export function passkeysAvailable(): boolean {
  return typeof window !== 'undefined' && window.isSecureContext && 'PublicKeyCredential' in window
    && Boolean(navigator.credentials)
}

function why(err: unknown): PasskeyError {
  const name = err instanceof DOMException ? err.name : ''
  if (name === 'NotAllowedError' || name === 'AbortError') return new PasskeyError('Angootha nahi laga, ya samay nikal gaya. Dobara dabaiye.')
  if (name === 'InvalidStateError') return new PasskeyError('Yeh phone pehle se juda hai.')
  if (name === 'SecurityError') return new PasskeyError('Angootha sirf localhost ya https par chalta hai.')
  return new PasskeyError('Angootha nahi chal paaya. Dobara koshish kijiye.')
}

/** Register her passkey on this phone (her fingerprint or screen lock). */
export async function createPasskey(options: Json): Promise<Json> {
  if (!passkeysAvailable()) throw new PasskeyError('Is browser mein angootha (passkey) nahi chalta.')
  try {
    const cred = await navigator.credentials.create({ publicKey: creationOptions(options) })
    if (!cred) throw new PasskeyError('Angootha nahi laga. Dobara dabaiye.')
    return credentialJson(cred as unknown as CredentialLike)
  } catch (err) {
    throw err instanceof PasskeyError ? err : why(err)
  }
}

/** Sign one proposal's challenge with her passkey. */
export async function signWithPasskey(options: Json): Promise<Json> {
  if (!passkeysAvailable()) throw new PasskeyError('Is browser mein angootha (passkey) nahi chalta.')
  try {
    const cred = await navigator.credentials.get({ publicKey: requestOptions(options) })
    if (!cred) throw new PasskeyError('Angootha nahi laga. Dobara dabaiye.')
    return credentialJson(cred as unknown as CredentialLike)
  } catch (err) {
    throw err instanceof PasskeyError ? err : why(err)
  }
}
