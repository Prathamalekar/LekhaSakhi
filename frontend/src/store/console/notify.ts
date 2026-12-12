// notify, set up by a people manager: her mobile number, and her "haan" to WhatsApp receipts and
// meeting reminders (the consent purpose `whatsapp_receipts`). The server sends; the phone only asks.
import { call } from '../../api/client'
import type { Id, MessageRow } from '../../api/types'

/** Her mobile number on file (the first valid one gets messages), and the profile version it came from. */
export async function phoneOf(memberId: Id): Promise<{ phone: string; version: number }> {
  const profile = await call('get', '/members/{member_id}/profile', { path: { member_id: memberId } })
  return { phone: profile.phones[0] ?? '', version: profile.version ?? 1 }
}

/** Save her mobile number (10 digits) and, when she said "haan", her consent to WhatsApp messages.
 *  `baseVersion` is the profile version the number was read from: if someone changed her number since,
 *  the server holds this one for a person to choose (returns the conflict's id) instead of overwriting. */
export async function saveReceipts(memberId: Id, phone: string, saidYes: boolean, noticeVersion: string,
  baseVersion?: number): Promise<string | null> {
  const saved = await call('patch', '/members/{member_id}/profile', { path: { member_id: memberId },
    body: { phones: [phone], base_version: baseVersion ?? null } })
  if (saidYes) {
    await call('post', '/members/{member_id}/consents', {
      path: { member_id: memberId },
      body: { purposes: ['whatsapp_receipts'], said: 'haan', notice_version: noticeVersion },
    })
  }
  return saved.conflict_id ?? null
}

/** The group's latest messages: kind and status only, never the words. */
export function messages(): Promise<MessageRow[]> {
  return call('get', '/messages')
}
