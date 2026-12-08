// Typed calls to every endpoint the screens use. Errors come back in one shape.
import type {
  ActionAnswer, Alternative, Amounts, AskOut, CashCount, Config, Confirmed, Expect, Field, Group, GroupIn, Id, Line, Meeting,
  MeetingListItem, Member, MemberIn, NotesOut, Phrases, Readback, Utterance, UtteranceKind,
  Source, Summary, Transaction, Understood,
} from './types'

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

  /** A sentence the member should hear, if the server gave one. */
  line(): Line | null {
    return this.speak ? { speak: this.speak, show: this.show } : null
  }
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  let res: Response
  try {
    res = await fetch(`/api${path}`, {
      method,
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, 'offline', 'Server tak nahi pahunch paaye. Kya app chal rahi hai?')
  }
  const data = await res.json().catch(() => null)
  if (!res.ok) {
    const e = data?.error
    throw new ApiError(res.status, e?.code ?? 'http_error', e?.message ?? res.statusText, e?.speak ?? null, e?.show)
  }
  return data as T
}

export const api = {
  config: () => call<Config>('GET', '/config'),
  phrases: () => call<Phrases>('GET', '/phrases'),
  group: () => call<Group>('GET', '/group'),
  saveGroup: (body: GroupIn) => call<Group>('POST', '/group', body),
  addMember: (body: MemberIn) => call<Member>('POST', '/members', body),
  removeMember: (id: Id) => call<{ ok: boolean }>('DELETE', `/members/${id}`),
  meetings: () => call<MeetingListItem[]>('GET', '/meetings'),
  startMeeting: (startNew = false) => call<Meeting>('POST', '/meetings', { start_new: startNew }),
  setAttendance: (meetingId: Id, presentIds: Id[]) =>
    call<{ ok: boolean }>('PUT', `/meetings/${meetingId}/attendance`, { present_member_ids: presentIds }),
  understand: (body: {
    meeting_id: Id
    member_id: Id | null
    expect: Expect
    alternatives: Alternative[]
    source: Source
  }) => call<Understood>('POST', '/understand', body),
  createTransaction: (body: {
    meeting_id: Id
    member_id: Id
    source: Source
    transcript?: string
    alternatives?: Alternative[]
  } & Amounts) => call<Transaction>('POST', '/transactions', body),
  confirm: (id: Id) => call<Confirmed>('POST', `/transactions/${id}/confirm`),
  correct: (id: Id, field: Field, amount: number) =>
    call<Transaction>('POST', `/transactions/${id}/correct`, { field, amount }),
  summary: (meetingId: Id) => call<Summary>('GET', `/meetings/${meetingId}/summary`),
  cashCount: (meetingId: Id, counted: number) =>
    call<CashCount>('POST', `/meetings/${meetingId}/cash-count`, { counted }),
  exportUrl: (meetingId: Id) => `/api/meetings/${meetingId}/export.csv`,
  addUtterance: (meetingId: Id, body: {
    kind: UtteranceKind
    text: string
    member_id?: Id | null
    alternatives?: Alternative[]
    confidence?: number | null
    source?: Source
  }) => call<Utterance>('POST', `/meetings/${meetingId}/utterances`, body),
  draftNotes: (meetingId: Id, force = false) => call<NotesOut>('POST', `/meetings/${meetingId}/notes/draft`, { force }),
  notes: (meetingId: Id) => call<NotesOut>('GET', `/meetings/${meetingId}/notes`),
  readback: (meetingId: Id) => call<Readback>('GET', `/meetings/${meetingId}/notes/readback`),
  approveSection: (meetingId: Id, key: string) =>
    call<NotesOut>('POST', `/meetings/${meetingId}/notes/sections/${key}/approve`),
  correctItem: (meetingId: Id, itemId: string, action: 'remove' | 'replace', text = '') =>
    call<{ section_key: string }>('POST', `/meetings/${meetingId}/notes/items/${itemId}/correct`, { action, text_hi: text }),
  approveNotes: (meetingId: Id) => call<NotesOut>('POST', `/meetings/${meetingId}/notes/approve`),
  notesExportUrl: (meetingId: Id, format: 'md' | 'json') => `/api/meetings/${meetingId}/notes/export?format=${format}`,
  ask: (body: { question: string; alternatives?: string[]; meeting_id?: Id | null; context_member_id?: Id | null }) =>
    call<AskOut>('POST', '/assistant/ask', body),
  answerAction: (id: Id, body: { text?: string; alternatives?: string[]; decision?: 'yes' | 'no' }) =>
    call<ActionAnswer>('POST', `/assistant/actions/${id}/answer`, body),
  reset: (withDemo: boolean) => call<Group | null>('POST', '/demo/reset', { with_demo: withDemo }),
}
