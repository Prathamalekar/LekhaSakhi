// Shapes returned by the FastAPI server (backend/app/schemas.py). Money is whole rupees.

export interface Line {
  speak: string // Devanagari, for the voice
  show: string  // Roman Hinglish, for the screen
}

export type Field = 'savings' | 'repayment' | 'fine'
export type Expect = 'amounts' | 'yes_no' | 'field' | 'one_amount' | 'cash_count' | 'balance_question'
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
  id: number
  name_roman: string
  name_devanagari: string
  savings_total: number
  loan_principal: number
  interest_due: number
}

export interface Group {
  id: number
  name: string
  savings_per_meeting: number
  interest_rate_percent_per_month: number
  meeting_frequency: string
  members: Member[]
}

export interface Meeting {
  id: number
  date: string
  status: 'open' | 'closed'
  expected_cash: number | null
  counted_cash: number | null
  resumed: boolean
  present_member_ids: number[]
}

export interface MeetingListItem {
  id: number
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
  id: number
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
  id: number
  meeting_id: number
  member_id: number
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
  member_id: number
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
  recheck_member_ids: number[]
  line: Line
}

export interface ProviderInfo {
  chosen: string
  active: string
  options: Record<string, string>
}

export interface Config {
  version: string
  providers: { stt: ProviderInfo; tts: ProviderInfo; llm_helper: ProviderInfo }
}

export type Phrases = Record<string, Line>
