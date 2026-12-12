// help: short spoken lessons ("Seekhiye") and what is new in this update ("Naya kya hai"). Every
// line comes from the server's phrase files, in her language. The version of the notes she last
// heard is kept on this phone, so a note is offered once.
import { call } from '../api/client'
import type { HelpIndex, Lesson, WhatsNew } from '../api/types'

const SEEN = 'lekhasakhi.whats_new_seen'

export function index(): Promise<HelpIndex> {
  return call('get', '/help')
}

export function lesson(topic: string): Promise<Lesson> {
  return call('get', '/help/lessons/{topic}', { path: { topic } })
}

/** The notes newer than the ones she heard (all of them the first time). */
export function whatsNew(all = false): Promise<WhatsNew> {
  const since = all ? null : seenVersion()
  return call('get', '/help/whats-new', { query: since ? { since } : {} })
}

export function seenVersion(): string | null {
  try { return localStorage.getItem(SEEN) } catch { return null }
}

export function markSeen(version: string): void {
  try { localStorage.setItem(SEEN, version) } catch { /* a private window: she hears it again, no harm */ }
}
