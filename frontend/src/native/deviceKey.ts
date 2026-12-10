// The phone's own P-256 key (section 6): the Android Keystore in A4, WebCrypto in the browser and
// tests (webDeviceKey.ts). It signs only the two kinds of message the server knows, each named by
// its prefix, so nothing else can ever be signed with it.

export const SIGNING_PREFIXES = ['lekhasakhi:device:', 'lekhasakhi:event:'] as const
/** `lekhasakhi:device:` for a sign-in proof, `lekhasakhi:event:` for a sync event's hash. */
export type SigningPrefix = typeof SIGNING_PREFIXES[number]

/** What the event log needs: signing. */
export interface Signer {
  /** ECDSA P-256 with SHA-256 over prefix + data: base64url, DER or r||s. Any other prefix is refused. */
  sign(prefix: SigningPrefix, data: Uint8Array<ArrayBuffer>): Promise<string>
}

/** The whole key, as store/session uses it. */
export interface DeviceKey extends Signer {
  /** Made once, then the same: the public key to bind (SubjectPublicKeyInfo DER, base64url). */
  ensure(): Promise<{ publicKey: string }>
}

export class UnknownPrefixError extends Error {
  constructor(prefix: string) {
    super(`the device key does not sign "${prefix}"`)
  }
}

export function checkPrefix(prefix: string): asserts prefix is SigningPrefix {
  if (!(SIGNING_PREFIXES as readonly string[]).includes(prefix)) throw new UnknownPrefixError(prefix)
}
