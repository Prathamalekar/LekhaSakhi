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

// ---- The two QRs -----------------------------------------------------------------------------

/** The group phone's QR: the ask, and what it is for, to be read aloud to her before she signs. */
export interface AskQr extends SignatureAsk {
  v: 1
  kind: 'offline_sign_ask'
  group_id: string
  /** The proposal's read-back (Devanagari to speak, roman to show), from the group phone's phrases. */
  speak: string
  show: string
}

/** Her phone's QR: her answer to that ask. */
export interface AnswerQr extends SignatureAnswer {
  v: 1
  kind: 'offline_sign_answer'
  subject_event_id: string
  nonce: string
}

const isText = (v: unknown): v is string => typeof v === 'string'

export function askQr(ask: SignatureAsk, groupId: string, line: { speak: string; show: string }): AskQr {
  return { v: 1, kind: 'offline_sign_ask', ...ask, group_id: groupId, speak: line.speak, show: line.show }
}

/** A scanned payload as an ask, or an error saying it is not one. */
export function readAsk(payload: Json): AskQr {
  const p = payload as Partial<AskQr>
  const texts = [p.subject_event_id, p.subject_hash, p.nonce, p.issued_at, p.group_id, p.speak, p.show]
  if (p.v !== 1 || p.kind !== 'offline_sign_ask' || !texts.every(isText)
    || !/^[0-9a-f]{64}$/.test(p.subject_hash!) || Number.isNaN(Date.parse(p.issued_at!))) {
    throw new OfflineError('not_an_ask', 'this QR does not ask for a signature')
  }
  return p as AskQr
}

export function answerQr(ask: SignatureAsk, answer: SignatureAnswer): AnswerQr {
  return {
    v: 1, kind: 'offline_sign_answer', subject_event_id: ask.subject_event_id, nonce: ask.nonce,
    person_id: answer.person_id, decision: answer.decision, reason: answer.reason ?? '', credential: answer.credential,
  }
}

/** A scanned payload as her answer to this very ask (same event, same nonce), or an error. */
export function readAnswer(payload: Json, ask: SignatureAsk): SignatureAnswer {
  const p = payload as Partial<AnswerQr>
  if (p.v !== 1 || p.kind !== 'offline_sign_answer' || !isText(p.person_id) || !p.credential
    || typeof p.credential !== 'object' || (p.decision !== 'approve' && p.decision !== 'reject')) {
    throw new OfflineError('not_an_answer', 'this QR is not an answer')
  }
  if (p.subject_event_id !== ask.subject_event_id || p.nonce !== ask.nonce) {
    throw new OfflineError('other_ask', 'this answer is for another ask')
  }
  if (p.decision === 'reject' && !(p.reason ?? '').trim()) throw new OfflineError('reason_needed', 'a no needs its reason')
  return { person_id: p.person_id, decision: p.decision, reason: p.reason ?? '', credential: p.credential as Json }
}

/** The WebAuthn request her phone makes for an ask: the S3 challenge, her fingerprint required. */
export async function askRequestOptions(ask: SignatureAsk, rpId: string): Promise<Json> {
  return {
    challenge: b64url(await offlineChallenge(ask.subject_hash, ask.nonce, ask.issued_at)),
    rpId, userVerification: 'required', timeout: 120_000, allowCredentials: [],
  }
}
