// Every failure from the server comes in one shape (docs/ANDROID_APP.md section 13):
//   {"error": {"code": "...", "message": "...", "speak": "...", "show": "..."}}
// Screens speak `speak` and show `show`. `message` is for logs only and is never shown.
import type { Line } from './types'

export class ApiError extends Error {
  status: number
  code: string
  speak: string | null
  show: string

  constructor(status: number, code: string, message: string, speak: string | null = null, show?: string) {
    super(message)
    this.status = status
    this.code = code
    this.speak = speak
    this.show = show ?? message
  }

  /** A sentence she should hear, if the server gave one. */
  line(): Line | null {
    return this.speak ? { speak: this.speak, show: this.show } : null
  }
}

const OFFLINE = 'Server tak nahi pahunch paaye. Kya internet chal raha hai?'
const UNKNOWN = 'Kuch gadbad hui. Dobara koshish kijiye.'

/** No answer at all: no network, or the server is down. Status 0. */
export function offlineError(): ApiError {
  return new ApiError(0, 'offline', OFFLINE)
}

/** The server's error body (or none) as an ApiError. */
export function errorFrom(status: number, data: unknown, statusText = ''): ApiError {
  const e = (data as { error?: Record<string, unknown> } | null)?.error
  const text = (key: string) => (typeof e?.[key] === 'string' ? (e[key] as string) : undefined)
  return new ApiError(status, text('code') ?? 'http_error', text('message') ?? (statusText || UNKNOWN),
    text('speak') ?? null, text('show'))
}

/** What to show for any failure: the server's `show`, or a plain sentence. */
export function shown(err: unknown): string {
  return err instanceof ApiError ? err.show : UNKNOWN
}
