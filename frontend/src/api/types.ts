// The app's names for the server's shapes. Each is the generated contract type (schema.d.ts, from
// openapi.json), so a change on the server shows up here as a compile error. Only small unions the
// server sends as plain strings, and a few JSON objects it does not describe, are written by hand.
import type { components } from './schema'

type S = components['schemas']

/** A record id: a ULID, 26 characters, made by the server. */
export type Id = string

/** {speak, show}: Devanagari for the voice, Roman Hindi for the screen. */
export type Line = S['PhraseOut']
export type Phrases = Record<string, Line>

export type Field = 'savings' | 'repayment' | 'fine'
export type Expect = S['UnderstandIn']['expect']
export type Source = NonNullable<S['RecordIn']['source']>
export type Alternative = S['AlternativeIn'] & { confidence: number }

export interface Amounts {
  savings?: number
  repayment?: number
  fine?: number
}

// ---- Group and members
export type Member = S['MemberOut']
export type Group = S['GroupOut']
export type Khata = S['KhataOut']
export type GroupIn = S['GroupIn']
export type MemberIn = S['MemberIn']
export type ConsentAnswer = S['ConsentAnswer']
export type ConsentNotice = S['NoticeOut']

// ---- Meetings
/** opening: waiting for the office bearers' fingerprints · open · closed: cash counted · sealed */
export type MeetingStatus = 'opening' | 'open' | 'closed' | 'sealed'
export type Meeting = S['MeetingOut']
export type MeetingListItem = S['MeetingListItem']
export type MemberStatus = 'absent' | 'waiting' | 'pending' | 'confirmed' | 'recheck'
export type MemberSummary = S['MemberSummary']
export type Summary = S['SummaryOut']
export type CashCount = S['CashCountOut']
export type Mark = S['MarkIn']
export type Agenda = S['AgendaOut']
export type Planned = S['PlannedOut']
export type Totals = S['MeetingTotalsOut']
export type CloseOut = S['CloseOut']
export type GroupTransactionIn = S['GroupTransactionIn']
export type GroupTransaction = S['GroupTransactionOut']
export type WithdrawalIn = S['WithdrawalIn']

/** The note counter: how many of each note, and coins in rupees. */
export type NoteKey = '500' | '200' | '100' | '50' | '20' | '10' | 'coins'
export type NoteCounts = Partial<Record<NoteKey, number>>

// ---- A member's turn
export type Turn = S['TurnOut']
export type Dues = S['DuesOut']
export type Understood = S['UnderstandOut']
export type Entry = S['EntryOut']
export type Transaction = S['TransactionOut']
export type Confirmed = S['ConfirmOut']
export type CorrectTurnOut = S['CorrectTurnOut']
export type Recheck = S['RecheckOut']

// ---- Office bearers, passkeys and approvals
export type Role = 'president' | 'secretary' | 'treasurer'
/** Who may sign a proposal: an office bearer, or the CRP (a lost phone's revocation or recovery). */
export type SignerRole = Role | 'crp'
export type OfficeBearer = S['OfficeBearerOut']
export type OfficeBearers = S['OfficeBearersOut']
export type ProposalKind = 'meeting_open' | 'meeting_seal' | 'loan' | 'withdrawal' | 'deposit' | 'correction'
  | 'group_payment' | 'office_bearers' | 'pause_money' | 'resume_money' | 'revoke_device' | 'recovery'
export type ProposalStatus = 'draft' | 'waiting' | 'approved' | 'executed' | 'rejected' | 'expired' | 'cancelled' | 'failed'
export type Signed = S['SignedOut']
export type Signer = S['SignerOut']
export type Proposal = S['ProposalOut']
export type ProposalStatusOut = S['StatusOut']
export type Involved = S['InvolvedOut']
export type Json = Record<string, unknown>

// ---- Signing in (S1, S4)
export type Me = S['MeOut']
export type Device = S['DeviceOut']
export type Enrolment = S['EnrolmentOut']
export type RoleRow = S['RoleOut']
export type Tokens = S['TokensOut']

// ---- Her space
export type Position = S['PositionOut']
export type Balance = S['BalanceOut']
export type LoanRow = S['LoanOut']
export type LoanDetail = S['LoanDetailOut']
export type Overdue = S['OverdueOut']
export type UpiLink = S['UpiLinkOut']
export type UpiRequest = S['UpiRequestLineOut']
export type Consents = S['ConsentsOut']
export type MessageRow = S['MessageOut']
export type Practice = S['PracticeOut']
export type Dispute = S['DisputeOut']
export type DisputeAnswer = S['DisputeAnswerOut']
export type EscalatedDispute = S['EscalatedOut']
export type Advice = S['AdviceOut']
export type BankAccount = S['BankAccountBalanceOut']
export type BankRow = S['StatementRowOut']
export type Scanned = S['ScannedOut']
export type StatementImport = S['StatementImportOut']
export type Reconciliation = S['ReconciliationOut']
export type GroupProfile = S['ProfileOut']
export type Bylaws = S['BylawsOut']
export type GroupBankAccount = S['BankAccountOut']
export type BankAccountIn = S['BankAccountIn']
export type Cutoff = S['CutoffOut']
export type LinkCode = S['LinkCodeOut']
export type FederationLink = S['LinkOut']
export type ProfileConflict = S['ProfileConflictOut']
export type MemberProfile = S['MemberProfileOut']
export type BalanceCall = S['BalanceCallOut']
export type PassbookSummary = S['PassbookOut']

// ---- Loans asked for in a meeting
export type LoanRequestIn = S['RequestIn']
export type LoanRequest = S['LoanRequestOut']
export type Appraisal = S['AppraisalOut']
export type DecisionIn = S['DecisionIn']
export type LoanRequestLine = S['LoanRequestLineOut']
export type DisbursementIn = S['DisbursementIn']

// ---- The books
export type BooksCheck = S['BooksCheckOut']
export type JournalRow = S['EntryRowOut']

// ---- Settings
export type ProviderInfo = S['ProviderOut']
export interface Config {
  version: string
  providers: {
    stt: ProviderInfo; tts: ProviderInfo; dictate?: ProviderInfo; llm_helper: ProviderInfo
    notes?: ProviderInfo & { model?: string }
    // Prototype services (docs/PROTOTYPE_PLAN.md); absent on an older server
    ocr?: ProviderInfo; whatsapp?: ProviderInfo; calls?: ProviderInfo; upi?: ProviderInfo
  }
}

// ---- Meeting notes (docs/NOTES_ARCHITECTURE.md). The notes are JSON the server does not describe.
export type UtteranceKind = S['UtteranceIn']['kind']
export type Utterance = S['UtteranceOut']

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

export type NotesOut = Omit<S['NotesOut'], 'notes'> & { notes: MeetingNotes }
export type ReadbackItem = S['ReadbackItemOut']
export type ReadbackSection = S['ReadbackSectionOut']
export type Readback = S['NotesReadbackOut']

// ---- Ask Sakhi. The drafted action is JSON the server does not describe.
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

export type AskOut = Omit<S['AskOut'], 'pending_action'> & { pending_action: PendingAction | null }
export type ActionAnswer = S['ActionAnswerOut']

// ---- Planner and livelihoods (her goals, schemes, income diary) and Ask Sakhi
export type Goal = S['GoalOut']
export type Goals = S['GoalsOut']
export type GoalDraft = S['GoalDraftOut']
export type GoalAnswer = S['GoalAnswerOut']
export type Scheme = S['SchemeOut']
export type SchemeMatch = S['MatchOut']
export type MySchemes = S['MySchemesOut']
export type Readiness = S['ReadinessOut']
export type Referral = S['ReferralOut']
export type Income = S['IncomeOut']
export type IncomeEntry = S['DiaryEntryOut']
export type EntryDraft = S['EntryDraftOut']
export type EntryAnswer = S['EntryAnswerOut']
export type Activity = S['ActivityOut']
export type PlanDraft = S['PlanDraftOut']
export type Plan = S['PlanOut']
export type PlanAnswer = S['PlanAnswerOut']
export type MessagePreferences = S['PreferencesOut']
export type MessagePreferencesAnswer = S['PreferencesAnswerOut']
export type MessageChannel = 'whatsapp' | 'voice_note' | 'none'
export type HelpIndex = S['HelpIndexOut']
export type Lesson = S['LessonOut']
export type WhatsNew = S['WhatsNewOut']
export type SakhiOut = S['SakhiOut']

// Federation: a VO's or CLF's view of its groups, and the community investment fund
export type FederationDashboard = S['DashboardOut']
export type GroupHealth = S['GroupHealthOut']
export type FederationAlert = S['AlertOut']
export type SealInbox = S['SealInboxOut']
export type CifLoan = S['CifOut']
export type CifList = S['CifListOut']
export type CifPayment = S['CifPaymentOut']
export type MeFederation = S['MeFederationOut']
