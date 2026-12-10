// pullChanges and loadSnapshot (section 7.2): what changed on the server comes back to the phone.
// The change feed names what changed, not its new contents; when something the meeting shows has
// changed, the group phone reads its snapshot again (one call), the directory when a member or
// the group changed, and the phrases when their version moved.
import { call } from '../api/client'
import { localTime } from './ids'
import type { Phone } from './log'

export interface PullResult {
  changes: number
  snapshot: boolean
  directory: boolean
}

/** What a new phone, or one back after a long gap, starts from. Only a bound phone that runs meetings.
 *  The spoken lines come too when their version moved, so the phone can speak with no network. */
export async function loadSnapshot(phone: Phone): Promise<void> {
  const snap = await call('get', '/sync/snapshot')
  const state = await phone.storage.sync()
  if (snap.phrases_version !== state.phrases_version || !(await phone.storage.cache('phrases'))) {
    await phone.storage.setCache('phrases', await call('get', '/phrases'))
  }
  await phone.storage.setCache('snapshot', snap)
  await phone.storage.setSync({
    ...state, cursor: Math.max(state.cursor, snap.cursor), phrases_version: snap.phrases_version, snapshot_at: localTime(),
  })
}

/** The member directory (names, name variants, roles), kept for offline turns. */
export async function loadDirectory(phone: Phone): Promise<void> {
  const dir = await call('get', '/directory')
  await phone.storage.setCache('directory', dir)
  await phone.storage.setSync({ ...(await phone.storage.sync()), directory_version: dir.version })
}

/** Read the change feed from the kept cursor until it is empty, then refresh what changed. */
export async function pullChanges(phone: Phone, opts: { snapshot?: boolean } = {}): Promise<PullResult> {
  const out: PullResult = { changes: 0, snapshot: false, directory: false }
  let state = await phone.storage.sync()
  const entities = new Set<string>()
  for (let page = 0; page < 1000; page++) {
    const feed = await call('get', '/sync/changes', { query: { cursor: state.cursor, limit: 500 } })
    for (const c of feed.changes) entities.add(c.entity)
    out.changes += feed.changes.length
    state = { ...state, cursor: feed.cursor }
    await phone.storage.setSync(state)
    if (!feed.more) break
  }
  await phone.storage.setSync({ ...state, last_sync_at: localTime() })
  const wantsSnapshot = opts.snapshot ?? true
  if (wantsSnapshot && (out.changes > 0 || !(await phone.storage.cache('snapshot')))) {
    await loadSnapshot(phone)
    out.snapshot = true
  }
  if (entities.has('member') || entities.has('group') || !(await phone.storage.cache('directory'))) {
    const before = (await phone.storage.sync()).directory_version
    await loadDirectory(phone)
    out.directory = before !== (await phone.storage.sync()).directory_version
  }
  return out
}
