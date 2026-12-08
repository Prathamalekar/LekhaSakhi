// Shapes returned by the FastAPI server (backend/app/schemas.py). Money is whole rupees.

// A record id: a ULID, 26 characters, made by the server (backend/app/core/ids.py).
export type Id = string

export interface Line {
  speak: string // Devanagari, for the voice
  show: string  // Roman Hinglish, for the screen
}

export type Field = 'savings' | 'repayment' | 'fine'
export type Expect = 'amounts' | 'yes_no' | 'field' | 'one_amount' | 'cash_count' | 'balance_question' | 'notes_action'
export type Source = 'browser' | 'sarvam' | 'vosk' | 'keypad'

export interface Alternative {
  text: string
  confidence: number
}

export interface Amounts {
  savings?: number
  repayment?: number
  fine?: number
}

export interface Member {
  id: Id
  name_roman: string
  name_devanagari: string
  savings_total: number
  loan_principal: number
  interest_due: number
}

export interface Group {
  id: Id
  name: string
  savings_per_meeting: number
  interest_rate_percent_per_month: number
  meeting_frequency: string
  opening_earnings: number
  khata: Khata
  members: Member[]
}

/** The group's money, computed: total bachat + earnings - loans out = available. */
export interface Khata {
  savings: number
  earnings: number
  loans_out: number
  corpus: number
  available: number
}

export interface Meeting {
  id: Id
  date: string
  status: 'open' | 'closed'
  expected_cash: number | null
  counted_cash: number | null
  resumed: boolean
  present_member_ids: Id[]
}

export interface MeetingListItem {
  id: Id
  date: string
  status: 'open' | 'closed'
  expected_cash: number | null
  counted_cash: number | null
  confirmed_total: number
  members_paid: number
}

export interface GroupIn {
  name: string
  savings_per_meeting: number
  interest_rate_percent_per_month: number
  meeting_frequency: 'weekly' | 'fortnightly' | 'monthly'
  opening_earnings?: number
}

export interface MemberIn {
  name_roman: string
  name_devanagari: string
  savings_total: number
  loan_principal: number
}

export interface Understood {
  result: string // clear | only_total | unclear | unusual | too_noisy | two_speakers | yes | no | ok
  savings: number | null
  repayment: number | null
  fine: number | null
  total: number | null
  answer: string | number | null
  line: Line | null
  warnings: string[]
  unusual: string[]
  transcript: string
}

export interface Entry {
  id: Id
  type: 'savings' | 'interest' | 'principal' | 'fine'
  amount: number
  status: 'pending' | 'confirmed' | 'corrected'
}

export interface Split {
  interest_due: number
  interest: number
  principal: number
  shortfall: number
  excess: number
}

export interface Transaction {
  id: Id
  meeting_id: Id
  member_id: Id
  status: string
  savings: number
  repayment: number
  fine: number
  total: number
  entries: Entry[]
  split: Split | null
  unusual: string[]
  read_back: Line
  shortfall_line: Line | null
}

export interface Confirmed {
  member: Member
  entries: Entry[]
  line: Line
}

export type MemberStatus = 'absent' | 'waiting' | 'pending' | 'confirmed' | 'recheck'

export interface MemberSummary {
  member_id: Id
  name_roman: string
  present: boolean
  status: MemberStatus
  savings: number
  repayment: number
  fine: number
}

export interface Summary {
  meeting: Meeting
  expected_cash: number
  members: MemberSummary[]
  line: Line
}

export interface CashCount {
  matches: boolean
  expected: number
  counted: number
  difference: number // expected - counted: positive = cash short
  recheck_member_ids: Id[]
  line: Line
}

export interface ProviderInfo {
  chosen: string
  active: string
  options: Record<string, string>
}

export interface Config {
  version: string
  providers: { stt: ProviderInfo; tts: ProviderInfo; llm_helper: ProviderInfo; notes?: ProviderInfo & { model?: string } }
}

export type Phrases = Record<string, Line>

// ---- Meeting notes (docs/NOTES_ARCHITECTURE.md) ----

export type UtteranceKind = 'payment_turn' | 'discussion' | 'closing_question'

export interface Utterance {
  id: string // u17
  seq: number
  kind: UtteranceKind
  member_id: Id | null
  text: string
  confidence: number | null
  spoken_at: string
  source: Source
}

export interface NotesMoney {
  savings: number
  repayment: number
  interest: number
  principal: number
  fine: number
  expected_cash: number
  counted_cash: number | null
  difference: number | null
  corrections: number
}

export interface MeetingNotes {
  meeting_id: Id
  group_name: string
  date: string
  attendance: { present: string[]; absent: string[] }
  money_summary: NotesMoney
  summary_en: string
  section_status: Record<string, 'pending' | 'approved'>
  meta: { drafted_by: string; prompt_version: string; warnings: string[] }
}

export interface NotesOut {
  version: number
  status: 'draft' | 'approved' | 'superseded'
  drafted_by: string
  warnings: string[]
  notes: MeetingNotes
  line: Line | null
}

export interface ReadbackItem {
  id: string
  number: number
  speak: string
  show: string
}

export interface ReadbackSection {
  key: string
  kind: 'approve' | 'uncertain'
  status: 'pending' | 'approved'
  speak: string
  show: string
  items: ReadbackItem[]
}

export interface Readback {
  version: number
  status: 'draft' | 'approved' | 'superseded'
  drafted_by: string
  intro: Line
  money: Line
  sections: ReadbackSection[]
  final: Line
}

// ---- LekhaSakhi assistant ----

export interface AskOut {
  question: string
  answer: Line
  tool: string
  args: Record<string, unknown>
  via: 'rules' | 'gemini' | 'fallback'
  model: string | null
  member_id: Id | null
  data: Record<string, unknown>
  notes: string[]
  pending_action: PendingAction | null
}

export interface PendingAction {
  id: Id
  kind: 'loan' | 'withdrawal' | 'deposit'
  member_id: Id
  member: string
  amount: number
  fund_before: number
  fund_after: number
  savings_after: number
  loan_after: number
  warnings: string[]
}

export interface ActionAnswer {
  result: 'confirmed' | 'cancelled' | 'unclear' | 'refused'
  answer: Line
  action_id: Id
  member_id: Id
  fund_balance: number
  savings_total: number
  loan_principal: number
}
