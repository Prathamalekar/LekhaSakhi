// The one way the app talks to the server: /api/v1, typed from the generated contract
// (schema.d.ts, made from openapi.json), so a call by an old shape does not compile.
//
// - Signed in on a phone, every call carries the access token. A 401 refreshes it once and tries
//   again; if that fails too, the error goes up and the app signs in again (store/session).
//   In the browser on localhost there is no token: the server's DEV_SIGN_IN answers.
// - Every write carries an Idempotency-Key, so a write sent twice is applied once (S5).
// - Reads that got no answer, or a 5xx, are tried again up to three times. A 4xx is never retried,
//   nor is a 503 (a speech, OCR or LLM provider is not running: the screen falls back instead).
//   No answer in 20 seconds counts as no network; just after that, reads are tried once only.
// Only this file calls fetch (a test checks it).
import { errorFrom, offlineError } from './errors'
import type { paths } from './schema'

export const BASE = '/api/v1'
/** The server, for the Android app (built in from VITE_SERVER_URL); empty in the browser, which is
 *  served by the server itself. */
export const SERVER = withoutTrailingSlashes(String(import.meta.env.VITE_SERVER_URL ?? ''))

function withoutTrailingSlashes(text: string): string {
  let end = text.length
  while (end > 0 && text[end - 1] === '/') end--
  return text.slice(0, end)
}

export type Method = 'get' | 'post' | 'put' | 'patch' | 'delete'
type Strip<K> = K extends `${typeof BASE}${infer R}` ? R : never
/** A route of the contract without its /api/v1 prefix, e.g. '/meetings/{meeting_id}/turns'. */
export type Route = Strip<keyof paths>
type Item<R extends Route> = paths[`${typeof BASE}${R}`]
/** The routes that answer to this method. */
export type RoutesFor<M extends Method> = { [R in Route]: Item<R>[M] extends undefined ? never : R }[Route]
type Op<R extends Route, M extends Method> = NonNullable<Item<R>[M]>

type Json<T> = T extends { content: { 'application/json': infer B } } ? B : undefined
type Answer<O> = O extends { responses: infer Rs }
  ? 200 extends keyof Rs ? Json<Rs[200]> : 201 extends keyof Rs ? Json<Rs[201]> : undefined
  : never
type BodyOf<O> = O extends { requestBody: { content: { 'application/json': infer B } } } ? B
  : O extends { requestBody?: { content: { 'application/json': infer B } } } ? B
    : never
type PathOf<O> = O extends { parameters: { path: infer P } } ? P : never
type QueryOf<O> = O extends { parameters: { query?: infer Q } } ? NonNullable<Q> : never

export interface Options<O> {
  path?: PathOf<O>
  query?: QueryOf<O>
  body?: BodyOf<O>
  /** For a write: the key that makes a retry safe. Made fresh when not given. */
  key?: string
  /** Signing in: sent without the token, and a 401 is not met with a refresh. */
  anonymous?: boolean
}

export type Answered<M extends Method, R extends RoutesFor<M>> = Answer<Op<R, M>>

/** Who is signed in: the token to send, and how to get a new one when it has expired. */
export interface Auth {
  token(): string | null
  refresh(): Promise<boolean>
}

let auth: Auth | null = null
let refreshing: Promise<boolean> | null = null

/** store/session sets this after signing in, and clears it on sign-out. */
export function setAuth(next: Auth | null): void {
  auth = next
  refreshing = null
}

/** Waits before each retry of a read; tests set these to zero. */
export const retryDelays = [300, 900, 2000]

/** timeoutMs: one request with no answer by then counts as no network. unreachableMs: after a
 *  request found no server, reads in this window are tried once, not retried, so a phone with no
 *  network falls back to what it kept at once. */
export const limits = { timeoutMs: 20_000, unreachableMs: 30_000 }

let unreachableAt: number | null = null

/** The last request found no server, a moment ago. Any answer from the server clears it. */
export function serverUnreachable(now = Date.now()): boolean {
  return unreachableAt !== null && now - unreachableAt < limits.unreachableMs
}

const WRITES = new Set<Method>(['post', 'put', 'patch', 'delete'])

/** A fresh Idempotency-Key: 26 characters the server accepts ([A-Za-z0-9_.:-]{8,100}). */
export function newKey(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(16))
  return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('').slice(0, 26)
}

/** '/meetings/{meeting_id}' with {meeting_id: 'X'} gives '/api/v1/meetings/X', plus the query. */
export function urlOf(route: string, path?: object, query?: object): string {
  const params = (path ?? {}) as Record<string, unknown>
  const filled = route.replace(/\{(\w+)\}/g, (_, name: string) => {
    if (params[name] === undefined || params[name] === null) throw new Error(`missing path parameter ${name}`)
    return encodeURIComponent(String(params[name]))
  })
  const search = new URLSearchParams()
  for (const [name, value] of Object.entries((query ?? {}) as Record<string, unknown>)) {
    if (value !== undefined && value !== null) search.append(name, String(value))
  }
  const q = search.toString()
  return `${SERVER}${BASE}${filled}${q ? `?${q}` : ''}`
}

let languageOf: (() => string) | null = null

/** Where the server learns her language (sent as X-Language, so its spoken lines are in it). */
export function languageFrom(source: (() => string) | null): void {
  languageOf = source
}

function headers(hasBody: boolean, key: string | undefined, anonymous = false): Headers {
  const h = new Headers()
  const lang = languageOf?.()
  if (lang) h.set('X-Language', lang)
  if (hasBody) h.set('Content-Type', 'application/json')
  if (key) h.set('Idempotency-Key', key)
  const token = anonymous ? null : auth?.token()
  if (token) h.set('Authorization', `Bearer ${token}`)
  return h
}

async function once(method: Method, url: string, body: unknown, key: string | undefined, anonymous: boolean): Promise<Response> {
  const hasBody = body !== undefined
  const form = typeof FormData !== 'undefined' && body instanceof FormData   // a file: the browser sets its own type
  try {
    const res = await fetch(url, {
      method: method.toUpperCase(),
      headers: headers(hasBody && !form, key, anonymous),
      body: hasBody ? (form ? body : JSON.stringify(body)) : undefined,
      signal: AbortSignal.timeout(limits.timeoutMs),
    })
    unreachableAt = null
    return res
  } catch {
    unreachableAt = Date.now()
    throw offlineError()
  }
}

/** The token expired: one refresh at a time, however many calls noticed. */
async function refreshed(): Promise<boolean> {
  if (!auth) return false
  refreshing ??= auth.refresh().catch(() => false).finally(() => { refreshing = null })
  return refreshing
}

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))

/** Sends the request with the rules above and gives back the raw answer, which is ok. */
async function send(method: Method, url: string, body: unknown, key: string | undefined, anonymous = false): Promise<Response> {
  const write = WRITES.has(method)
  const k = write ? (key ?? newKey()) : undefined
  const knownAway = serverUnreachable()
  for (let attempt = 0; ; attempt++) {
    let res: Response
    try {
      res = await once(method, url, body, k, anonymous)
    } catch (err) {
      if (write || knownAway || attempt >= retryDelays.length) throw err
      await sleep(retryDelays[attempt])
      continue
    }
    if (res.status === 401 && !anonymous && auth?.token() && await refreshed()) {
      res = await once(method, url, body, k, false)  // the same key: it cannot post twice
    }
    if (res.ok) return res
    const retry = !write && res.status >= 500 && res.status !== 503 && attempt < retryDelays.length
    if (!retry) throw errorFrom(res.status, await res.json().catch(() => null), res.statusText)
    await sleep(retryDelays[attempt])
  }
}

/** Call one route of the contract. The path, query, body and answer are checked against it. */
export async function call<M extends Method, R extends RoutesFor<M>>(
  method: M, route: R, opts: Options<Op<R, M>> = {},
): Promise<Answered<M, R>> {
  const res = await send(method, urlOf(route, opts.path, opts.query), opts.body, opts.key, opts.anonymous)
  if (res.status === 204) return undefined as Answered<M, R>
  return (await res.json().catch(() => undefined)) as Answered<M, R>
}

/** A file sent to a POST route (a passbook photo, a bank statement, a cut-off sheet), with the token
 *  and an Idempotency-Key like any write. */
export async function upload<R extends RoutesFor<'post'>>(route: R, opts: Pick<Options<Op<R, 'post'>>, 'path'>, form: FormData): Promise<Answered<'post', R>> {
  const res = await send('post', urlOf(route, opts.path), form, undefined)
  return (await res.json().catch(() => undefined)) as Answered<'post', R>
}

/** A file from a GET route (a CSV, a LokOS workbook), fetched with the token. */
export async function download<R extends RoutesFor<'get'>>(route: R, opts: Pick<Options<Op<R, 'get'>>, 'path' | 'query'> = {}): Promise<Blob> {
  const res = await send('get', urlOf(route, opts.path, opts.query), undefined, undefined)
  return res.blob()
}

/** A public file from another site (the phone's own offline model), read in parts so the screen
 *  can say how far it got. No token is sent; the caller checks the file's hash. */
export async function fetchPublic(url: string, onBytes?: (received: number) => void): Promise<Blob> {
  let res: Response
  try {
    res = await fetch(url)
  } catch {
    throw offlineError()
  }
  if (!res.ok || !res.body) throw errorFrom(res.status, null, res.statusText)
  const reader = res.body.getReader()
  const parts: Uint8Array<ArrayBuffer>[] = []
  let received = 0
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    parts.push(value)
    received += value.length
    onBytes?.(received)
  }
  return new Blob(parts)
}
