// Shapes returned by the FastAPI server (backend/app/schemas.py). Money is whole rupees.

// A record id: a ULID, 26 characters, made by the server (backend/app/core/ids.py).
export type Id = string

export interface Line {
  speak: string // Devanagari, for the voice
  show: string  // Roman Hinglish, for the screen
}

export type Field = 'savings' | 'repayment' | 'fine'
export type Expect = 'amounts' | 'yes_no' | 'field' | 'one_amount' | 'cash_count' | 'balance_question' | 'notes_action'
export type Source = 'browser' | 'server' | 'sarvam' | 'wispr' | 'keypad'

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

/** opening: waiting for the office bearers' fingerprints · open · closed: cash counted · sealed */
export type MeetingStatus = 'opening' | 'open' | 'closed' | 'sealed'

export interface Meeting {
  id: Id
  number: number
  type: 'regular' | 'cutoff'
  date: string
  status: MeetingStatus
  verified: boolean            // three office bearers opened it
  opening_reason: string       // why it opened with two
  expected_cash: number | null
  counted_cash: number | null
  cash_reason: string
  resumed: boolean
  present_member_ids: Id[]
  opening_proposal_id: Id | null
  seal_proposal_id: Id | null
  waiting_proposals: number
}

export interface MeetingListItem {
  id: Id
  number: number
  date: string
  status: MeetingStatus
  verified: boolean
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

/** Her answer to the consent notice, as heard. No member is saved without it. */
export interface ConsentAnswer {
  purposes: string[]
  said: string
  notice_version: string
  language?: string
}

export interface ConsentNotice {
  version: string
  purposes: string[]
  lines: Line[] // the notice, then one line per purpose
}

export interface MemberIn {
  name_roman: string
  name_devanagari: string
  savings_total: number
  loan_principal: number
  consent: ConsentAnswer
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
  explained: boolean // a difference came with its reason
  closed: boolean    // the money part is over: next, the seal
  waiting_proposals: number
  recheck_member_ids: Id[]
  line: Line
}

/** The note counter: how many of each note, and coins in rupees. */
export type NoteKey = '500' | '200' | '100' | '50' | '20' | '10' | 'coins'
export type NoteCounts = Partial<Record<NoteKey, number>>

// ---- Office bearers, passkeys and approvals ----

export type Role = 'president' | 'secretary' | 'treasurer'
/** Who may sign a proposal: an office bearer, or the CRP (a lost phone's revocation or recovery). */
export type SignerRole = Role | 'crp'

export interface OfficeBearer {
  role: Role
  person_id: Id
  name: string
  member_id: Id | null
  has_passkey: boolean
}

export interface OfficeBearers {
  locked: boolean // once anyone has a passkey, only the office bearers can change the posts
  office_bearers: OfficeBearer[]
}

export type ProposalKind = 'meeting_open' | 'meeting_seal' | 'loan' | 'withdrawal' | 'deposit' | 'correction'
  | 'office_bearers' | 'pause_money' | 'resume_money' | 'revoke_device' | 'recovery'
export type ProposalStatus = 'draft' | 'waiting' | 'approved' | 'executed' | 'rejected' | 'expired' | 'cancelled' | 'failed'

export interface Signed {
  person_id: Id
  name: string
  role: SignerRole
  decision: 'approve' | 'reject'
  reason: string
  signed_at: string
}

export interface Signer {
  person_id: Id
  name: string
  role: SignerRole
  member_id: Id | null
  can_sign: boolean
  why_not: string | null // no_passkey | own_request | signed_already | not_present | not_waiting | ...
}

export interface Proposal {
  id: Id
  kind: ProposalKind
  status: ProposalStatus
  meeting_id: Id | null
  for_member_id: Id | null
  payload: Record<string, unknown>
  payload_hash: string
  required_count: number
  approvals: number
  signed: Signed[]
  signers: Signer[]
  read_back: Line   // what is being decided, said before anyone signs
  status_line: Line // where it stands now
  reason: string
  result: Record<string, unknown>
  expires_at: string
}

/** "Hisaab jaanchiye": fine, or the first problem in plain words. */
export interface BooksCheck {
  ok: boolean
  entries: number
  seals: number
  problem: string | null
  seq: number | null
  line: Line
}

export interface JournalRow {
  id: Id
  seq: number
  kind: string // opening | turn | proposal | reversal | adjustment
  narration: string
  meeting_id: Id | null
  member_id: Id | null
  amount: number
  created_at: string
  reversed_by: Id | null
}

export interface ProviderInfo {
  chosen: string
  active: string
  options: Record<string, string>
}

export interface Config {
  version: string
  providers: {
    stt: ProviderInfo; tts: ProviderInfo; dictate?: ProviderInfo; llm_helper: ProviderInfo
    notes?: ProviderInfo & { model?: string }
  }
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
  result: 'submitted' | 'cancelled' | 'unclear' | 'refused'
  answer: Line
  action_id: Id
  member_id: Id
  fund_balance: number
  savings_total: number
  loan_principal: number
  status: ProposalStatus // waiting: the office bearers' fingerprints come next
  needs: number
}
