// Passkeys on Android (section 6, D3): our Passkeys plugin over Credential Manager. It takes and
// gives the same JSON the browser's WebAuthn does (base64url), so the server checks it the same
// way, with the origin android:apk-key-hash:<the app's certificate> (S4). The rp id is the site
// (lekhasakhi.onera.in), whose /.well-known/assetlinks.json names this app.
import { PasskeysNative } from './plugins'

export type Json = Record<string, unknown>

export class PasskeyCancelled extends Error {
  constructor() {
    super('passkey cancelled')
  }
}

/** Why the plugin refused, from its reject code: her passkey is already here, or none of hers is. */
export function refusal(err: unknown): 'already_here' | 'not_here' | null {
  const code = (err as { code?: unknown } | null)?.code
  return code === 'already_here' || code === 'not_here' ? code : null
}

function fromNative(text: string): Json {
  const value = JSON.parse(text) as Json
  return value
}

/** Her new passkey: options from POST /people/{id}/passkeys/options, as JSON. */
export async function createPasskeyNative(options: Json): Promise<Json> {
  const out = await PasskeysNative.create({ requestJson: JSON.stringify(options) })
  if (out.cancelled) throw new PasskeyCancelled()
  return fromNative(out.responseJson)
}

/** Her fingerprint over a challenge: the options as JSON (online from the server, offline from the ask). */
export async function signWithPasskeyNative(options: Json): Promise<Json> {
  const out = await PasskeysNative.get({ requestJson: JSON.stringify(options) })
  if (out.cancelled) throw new PasskeyCancelled()
  return fromNative(out.responseJson)
}
