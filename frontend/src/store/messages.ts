// Her messages (notify): how they come to her phone (a written WhatsApp message, a voice note or
// none), in which language, and the hour reminders come. She says it; the server hears it by fixed
// rules, reads it back, and her "haan" keeps it.
import { call } from '../api/client'
import type { Id, MessageChannel, MessagePreferences, MessagePreferencesAnswer } from '../api/types'

export function preferences(memberId: Id): Promise<MessagePreferences> {
  return call('get', '/members/{member_id}/message-preferences', { path: { member_id: memberId } })
}

export function choose(memberId: Id, body: {
  words?: string
  channel?: MessageChannel | null
  language?: string | null
  remind_hour?: number | null
}): Promise<MessagePreferences> {
  return call('post', '/members/{member_id}/message-preferences', { path: { member_id: memberId }, body })
}

export function answer(preferenceId: Id, said: { text?: string; decision?: 'yes' | 'no' }): Promise<MessagePreferencesAnswer> {
  return call('post', '/notify/preferences/{preference_id}/answer', { path: { preference_id: preferenceId }, body: said })
}
