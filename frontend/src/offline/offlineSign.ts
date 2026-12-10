// Signatures made offline (S3, section 7.4). The group phone shows a QR asking for a signature on a
// request event (its hash, a fresh nonce, the time). Her phone computes the same challenge, she
// touches her fingerprint, and her phone shows its answer as a QR; the group phone appends that
// as a `signature.offline` event, and the server checks it at sync (approvals.add_offline_signature).
import { b64url, sha256, utf8 } from './canonical'
import { localTime } from './ids'
import { appendEvent, OfflineError, type Phone } from './log'
import type { Json, StoredEvent } from './types'

const OFFLINE_PREFIX = 'lekhasakhi:offline-sign:'
/** The server refuses a signature asked for more than 72 hours before it syncs. */
export const OFFLINE_SIGN_MAX_MS = 72 * 60 * 60 * 1000

/** What the group phone's QR carries: the request event, and the nonce and time of this ask. */
export interface SignatureAsk {
  subject_event_id: string
  subject_hash: string
  nonce: string
  issued_at: string
}

/** Her phone's answer, carried back by QR: her WebAuthn assertion over the challenge. */
export interface SignatureAnswer {
  person_id: string
  decision: 'approve' | 'reject'
  reason?: string
  credential: Json
}

/** sha256("lekhasakhi:offline-sign:" + hash + ":" + nonce + ":" + issued_at), as both phones compute it. */
export function offlineChallenge(subjectHash: string, nonce: string, issuedAt: string): Promise<Uint8Array<ArrayBuffer>> {
  return sha256(utf8(`${OFFLINE_PREFIX}${subjectHash}:${nonce}:${issuedAt}`))
}

/** A fresh ask for a signature on this event: 16 random bytes and the time now. */
export function askFor(subject: StoredEvent, now = new Date()): SignatureAsk {
  return {
    subject_event_id: subject.id,
    subject_hash: subject.hash,
    nonce: b64url(crypto.getRandomValues(new Uint8Array(16))),
    issued_at: localTime(now),
  }
}

/** Her answer arrived: it goes in the log, to be checked by the server at sync. */
export function addOfflineSignature(phone: Phone, ask: SignatureAsk, answer: SignatureAnswer, meetingId: string | null,
  now = Date.now()): Promise<StoredEvent> {
  if (now - Date.parse(ask.issued_at) > OFFLINE_SIGN_MAX_MS) {
    return Promise.reject(new OfflineError('offline_sign_too_old', 'asked more than 72 hours ago: ask her again'))
  }
  return appendEvent(phone, 'signature.offline', {
    subject_event_id: ask.subject_event_id, person_id: answer.person_id, decision: answer.decision,
    reason: answer.reason ?? '', nonce: ask.nonce, issued_at: ask.issued_at, credential: answer.credential,
  }, { meetingId })
}
