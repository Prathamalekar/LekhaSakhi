// notify, set up by a people manager: her mobile number, and her "haan" to WhatsApp receipts and
// meeting reminders (the consent purpose `whatsapp_receipts`). The server sends; the phone only asks.
import { call } from '../../api/client'
import type { Id, MessageRow } from '../../api/types'

/** Her mobile numbers on file (the first valid one gets messages). */
export async function phoneOf(memberId: Id): Promise<string> {
  const profile = await call('get', '/members/{member_id}/profile', { path: { member_id: memberId } })
  return profile.phones[0] ?? ''
}

/** Save her mobile number (10 digits) and, when she said "haan", her consent to WhatsApp messages. */
export async function saveReceipts(memberId: Id, phone: string, saidYes: boolean, noticeVersion: string): Promise<void> {
  await call('patch', '/members/{member_id}/profile', { path: { member_id: memberId }, body: { phones: [phone] } })
  if (saidYes) {
    await call('post', '/members/{member_id}/consents', {
      path: { member_id: memberId },
      body: { purposes: ['whatsapp_receipts'], said: 'haan', notice_version: noticeVersion },
    })
  }
}

/** The group's latest messages: kind and status only, never the words. */
export function messages(): Promise<MessageRow[]> {
  return call('get', '/messages')
}
