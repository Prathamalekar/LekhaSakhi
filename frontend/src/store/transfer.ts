// Data by QR (offline/transfer.ts): the meeting phone shows its events, encrypted for the admin's
// screen; the admin's screen collects them, keeps a CSV and, once online, carries them to the server.
import { call } from '../api/client'
import { onAndroid } from '../native/platform'
import { ScanCancelled, scanFrames } from '../native/qr'
import { FrameSet, fromFrames, QrError } from '../offline/qrFrames'
import {
  check, eventsToSend, joinParts, makeReceiver, partsFor, receiverKey, type Receiver, type Transfer,
} from '../offline/transfer'
import { transferCsv } from '../flow/transferCsv'
import { keepFile } from './files'
import { groupPhone } from './groupPhone'
import { ApiError, type Id } from './types'

export type { Receiver, Transfer }
export { ScanCancelled, joinParts, check as checkTransfer }

const BATCH = 50

function refused(code: string, show: string): ApiError {
  return new ApiError(422, code, code, null, show)
}

/** The meeting phone: this phone keeps the meeting's signed log. */
export const canSendByQr = (): boolean => groupPhone() !== null

/** Android's camera reads the frames itself (the QrScanner plugin); a browser uses components/QrCamera. */
export const scansNatively = (): boolean => onAndroid()

/** The admin's screen: a one-time key, shown as a QR, that only this page can open frames with. */
export function receiver(): Promise<Receiver> {
  return makeReceiver()
}

/** Frames as the browser camera reads them, in any order: progress, then the payload. */
export function frameCollector() {
  const set = new FrameSet()
  return {
    add: (text: string) => set.add(text),
    get have() { return set.have },
    get need() { return set.need },
    get complete() { return set.complete },
    payload: () => set.payload(),
  }
}

/** One part, opened with this screen's key. A QR from another screen or a changed one says why. */
export async function openPart(r: Receiver, payload: Awaited<ReturnType<typeof fromFrames>>): Promise<Transfer> {
  try {
    return await r.open(payload)
  } catch (err) {
    if (err instanceof QrError) {
      throw refused(err.code, 'Yeh QR is screen ke liye nahi bana, ya raaste mein badal gaya. Phone par phir se QR banaiye.')
    }
    throw err
  }
}

/** On Android: read every frame with the camera and open them. */
export async function scanPartNatively(r: Receiver): Promise<Transfer> {
  return openPart(r, await fromFrames(await scanFrames('Meeting phone ka QR dikhaiye')))
}

/** The meeting phone: scan the admin's key QR, then make the frames to show, in parts. */
export async function framesForAdmin(): Promise<string[][]> {
  const phone = groupPhone()
  if (!phone) throw refused('not_meeting_phone', 'Yeh meeting ka phone nahi hai.')
  let key: string
  try {
    key = receiverKey(await fromFrames(await scanFrames('Admin ki screen ka QR dikhaiye')))
  } catch (err) {
    if (err instanceof ScanCancelled) throw err
    throw refused('not_a_receiver', 'Yeh admin ki screen ka QR nahi hai. "QR scan kijiye" wali screen ka QR dikhaiye.')
  }
  const events = eventsToSend(await phone.storage.events())
  if (events.length === 0) throw refused('nothing_to_send', 'Is phone par abhi koi baithak nahi hai. Bhejne ko kuch nahi.')
  const snap = await phone.storage.cache<{ members: { id: string; name_roman: string; name_devanagari?: string | null }[] }>('snapshot')
  const names: Record<string, [string, string]> = {}
  for (const m of snap?.members ?? []) names[m.id] = [m.name_devanagari ?? m.name_roman, m.name_roman]
  return partsFor(key, { group_id: phone.groupId, device_id: phone.deviceId, made_at: new Date().toISOString(), names }, events)
}

/** The CSV, saved (browser) or opened (Android). */
export function keepCsv(t: Transfer): Promise<void> {
  const now = new Date()
  const day = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`
  return keepFile(new Blob(['﻿', transferCsv(t.events, t.names)], { type: 'text/csv' }), `meeting-qr-${day}.csv`)
}

export interface Carried { accepted: number; duplicate: number; refused: number; firstRefusal: string | null }

/** Online: hand the events to the server, which checks each against the meeting phone's key. */
export async function carry(t: Transfer, groupId: Id): Promise<Carried> {
  const out: Carried = { accepted: 0, duplicate: 0, refused: 0, firstRefusal: null }
  for (let i = 0; i < t.events.length; i += BATCH) {
    const { results } = await call('post', '/groups/{group_id}/sync/relay', {
      path: { group_id: groupId },
      body: { device_id: t.device_id, events: t.events.slice(i, i + BATCH) },
    })
    for (const r of results) {
      if (r.status === 'accepted') out.accepted += 1
      else if (r.status === 'duplicate') out.duplicate += 1
      else {
        out.refused += 1
        out.firstRefusal ??= r.show ?? r.code ?? null
      }
    }
    if (results.some((r) => r.status === 'refused')) break
  }
  return out
}
