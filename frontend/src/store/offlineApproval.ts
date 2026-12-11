// Approvals by QR with no network (S3, A5). The group phone asks; each office bearer's own phone
// reads the ask aloud, takes her fingerprint and answers; the group phone scans the answer into its
// log as `signature.offline`, and the server checks it at sync. Nothing here moves money: until the
// server has verified the signatures, the phone says "manzoor, jaanch baaki" (approved, check pending).
import { SERVER } from '../api/client'
import { signWithPasskey } from '../api/passkey'
import { onAndroid } from '../native/platform'
import { PasskeyCancelled, signWithPasskeyNative } from '../native/passkeys'
import { qrMatrix, ScanCancelled, scanFrames } from '../native/qr'
import {
  addOfflineSignature, answerQr, askFor, askQr, askRequestOptions, readAnswer, readAsk, type AskQr, type SignatureAsk,
} from '../offline/offlineSign'
import { OfflineError } from '../offline/log'
import { flushOutbox } from '../offline/outbox'
import { fromFrames, QrError, toFrames } from '../offline/qrFrames'
import type { Json, StoredEvent } from '../offline/types'
import { dateLine, say, toWords, type Line } from '../voice/readback'
import { groupPhone, localMeeting, summary } from './groupPhone'
import * as session from './session'
import { ApiError, type Id } from './types'

export type { AskQr } from '../offline/offlineSign'
export { qrMatrix }

/** The site passkeys belong to (WebAuthn's rp id): the server's own host. */
export function rpId(): string {
  const configured = String(import.meta.env.VITE_RP_ID ?? '')
  if (configured) return configured
  if (SERVER) return new URL(SERVER).hostname
  return typeof location === 'undefined' ? 'localhost' : location.hostname
}

type PasskeySigner = (options: Json) => Promise<Record<string, unknown>>
let passkeySigner: PasskeySigner | null = null

/** Tests hand in a software passkey; the app uses the phone's (Android) or the browser's. */
export function setPasskeySigner(next: PasskeySigner | null): void {
  passkeySigner = next
}

const signerNow = (): PasskeySigner => passkeySigner ?? (onAndroid() ? signWithPasskeyNative : signWithPasskey)

/** This phone shows asks by QR: the bound group phone. */
export const canAskByQr = (): boolean => groupPhone() !== null

/** This phone can scan an ask and sign it: her own Android phone (the camera is a native plugin). */
export const canScanQr = (): boolean => onAndroid() && groupPhone() === null

/** She closed the camera or the fingerprint prompt: not an error, just back one step. */
export const wasCancelled = (err: unknown): boolean => err instanceof ScanCancelled || err instanceof PasskeyCancelled

function refused(code: string, show: string, speak: string | null = null): ApiError {
  return new ApiError(422, code, code, speak, show)
}

function asApiError(err: unknown): unknown {
  if (err instanceof QrError) return refused(err.code, 'Yeh QR samajh nahi aaya. Dobara scan kijiye.')
  if (err instanceof OfflineError) {
    const show: Record<string, string> = {
      not_an_ask: 'Yeh manzoori ka QR nahi hai.',
      not_an_answer: 'Yeh jawab ka QR nahi hai.',
      other_ask: 'Yeh jawab kisi aur QR ka hai. Naya QR scan karwaiye.',
      reason_needed: 'Nahi ke saath kaaran chahiye.',
      offline_sign_too_old: 'Yeh QR 72 ghante se purana hai. Naya QR banaiye.',
    }
    return refused(err.code, show[err.code] ?? 'Yeh nahi ho saka.')
  }
  return err
}

// ---- The group phone --------------------------------------------------------------------------

export type Subject = 'meeting.started' | 'meeting.seal_requested'

/** What the group phone shows: the ask's frames and its line, and who has said yes so far. */
export interface OpenAsk {
  ask: SignatureAsk
  frames: string[]
  line: Line
  meetingId: Id
}

function phone() {
  const p = groupPhone()
  if (!p) throw refused('not_group_phone', 'Yeh kaam samooh ke phone par hota hai.')
  return p
}

async function subjectEvent(meetingId: Id, type: Subject): Promise<StoredEvent> {
  const events = (await phone().storage.events(meetingId)).filter((e) => e.type === type && e.status !== 'refused')
  const subject = events.at(-1)
  if (!subject) throw refused('subject_unknown', 'Is baithak ka yeh kaam is phone par nahi hua.')
  return subject
}

/** The line read to her: the same proposal read-back the server would give. */
function lineFor(type: Subject, subject: StoredEvent, number: number, extra: { total?: number; counted?: number }): Line {
  // As approvals.proposals.describe does: the meeting's number as a count, the money as rupees.
  const count: Line = { speak: toWords(number), show: String(number) }
  if (type === 'meeting.started') {
    return say('proposal_meeting_open', { date: dateLine(String((subject.body as Json).date)), number: count })
  }
  return say('proposal_meeting_seal', { number: count, total: extra.total ?? 0, counted: extra.counted ?? 0 })
}

/** The meeting's number, and for the seal what was collected and counted, as the phone knows them. */
async function factsOf(p: NonNullable<ReturnType<typeof groupPhone>>, meetingId: Id, type: Subject) {
  const m = await localMeeting(p, meetingId)
  if (type === 'meeting.started') return { number: m.number }
  // As meetings.seal does: every confirmed turn's savings, repayment and fine.
  const s = await summary(p, meetingId)
  const total = s.members.reduce((n, x) => n + x.savings + x.repayment + x.fine, 0)
  return { number: m.number, total, counted: m.counted_cash ?? 0 }
}

/** A fresh ask for the office bearers' signatures on the meeting's opening or its seal. */
export async function askOffline(meetingId: Id, type: Subject, meeting?: { number: number; total?: number; counted?: number }): Promise<OpenAsk> {
  const p = phone()
  const subject = await subjectEvent(meetingId, type)
  const ask = askFor(subject)
  const facts = meeting ?? await factsOf(p, meetingId, type)
  const line = lineFor(type, subject, facts.number, facts)
  return { ask, line, meetingId, frames: await toFrames(askQr(ask, p.groupId, line) as unknown as Json) }
}

/** Who has said yes and no, by QR on this phone, to the meeting's opening or seal. */
export async function offlineAnswers(meetingId: Id, type: Subject): Promise<{ approved: string[]; rejected: string[] }> {
  const events = await phone().storage.events(meetingId)
  const subject = events.filter((e) => e.type === type && e.status !== 'refused').at(-1)
  const answers = events.filter((e) => e.type === 'signature.offline' && e.status !== 'refused'
    && subject && (e.body as Json).subject_event_id === subject.id)
  const by = (d: string) => [...new Set(answers.filter((e) => (e.body as Json).decision === d).map((e) => String((e.body as Json).person_id)))]
  return { approved: by('approve'), rejected: by('reject') }
}

/** Her answer, scanned: checked against the ask, then into the log, and sent when there is network. */
export async function takeAnswer(open: OpenAsk, frames: string[]): Promise<{ personId: string; decision: 'approve' | 'reject' }> {
  const p = phone()
  try {
    const answer = readAnswer(await fromFrames(frames), open.ask)
    const done = await addOfflineSignature(p, open.ask, answer, open.meetingId)
    await flushOutbox(p).catch(() => null)                 // no network: it waits in the outbox
    const now = (await p.storage.events(open.meetingId)).find((e) => e.id === done.id)
    if (now?.status === 'refused') throw new ApiError(409, now.error_code ?? 'refused', 'refused', now.speak, now.show ?? 'Yeh nahi ho saka.')
    return { personId: answer.person_id, decision: answer.decision }
  } catch (err) {
    throw asApiError(err)
  }
}

// ---- Her phone ------------------------------------------------------------------------------

/** Open the camera and read a QR, frame after frame. */
export function scanQr(prompt: string): Promise<string[]> {
  return scanFrames(prompt)
}

/** A scanned ask, checked: what she is asked to sign. */
export async function readAskFrames(frames: string[]): Promise<AskQr> {
  try {
    return readAsk(await fromFrames(frames))
  } catch (err) {
    throw asApiError(err)
  }
}

/** Her fingerprint over the ask (after she heard it and said yes or no), and her answer's frames. */
export async function answerAsk(ask: AskQr, decision: 'approve' | 'reject', reason = ''): Promise<string[]> {
  const me = await session.keptMe()
  if (!me) throw refused('not_signed_in', 'Pehle apna phone jodiye.')
  if (me.device?.kind === 'group_phone') throw refused('group_phone_signs', 'Samooh ke phone se hastakshar nahi hote. Apne phone se kijiye.')
  if (decision === 'reject' && !reason.trim()) throw refused('reason_needed', 'Nahi ke saath kaaran chahiye.')
  const credential = await signerNow()(await askRequestOptions(ask, rpId()))
  return toFrames(answerQr(ask, { person_id: me.person_id, decision, reason: reason.trim(), credential: credential as Json }) as unknown as Json)
}
