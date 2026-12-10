// offlineApprovalMachine (section 10), one for each phone. Pure: each step says its next effect,
// and the screen does it (show a QR, open the camera, speak, ask for her fingerprint).
//
// Group phone:  showing (the ask's QR) -> scanning (her answer) -> checking -> showing ... -> done
// Her phone:    scanning (the ask) -> reading (the line aloud) -> deciding (haan / nahi + reason)
//               -> signing (her fingerprint) -> answering (her QR, for the group phone to scan)

// ---- The group phone --------------------------------------------------------------------------

export type AskerPhase = 'showing' | 'scanning' | 'checking' | 'done'
export type AskerEffect = 'scan' | 'check' | null

export interface AskerState {
  phase: AskerPhase
  /** Who has answered yes, and who no, so far (person ids). */
  approved: string[]
  rejected: string[]
  needed: number
  /** The frames scanned and waiting to be checked. */
  scanned: string[] | null
  note: string | null
  effect: AskerEffect
}

export type AskerEvent =
  | { type: 'LOADED'; approved: string[]; rejected: string[] }
  | { type: 'SCAN' }
  | { type: 'SCANNED'; frames: string[] }
  | { type: 'CANCELLED' }
  | { type: 'CHECKED'; personId: string; decision: 'approve' | 'reject' }
  | { type: 'REFUSED'; note: string }

export function asker(needed: number, approved: string[] = []): AskerState {
  return {
    phase: approved.length >= needed ? 'done' : 'showing', approved: [...approved], rejected: [], needed,
    scanned: null, note: null, effect: null,
  }
}

export function askerStep(s: AskerState, e: AskerEvent): AskerState {
  switch (e.type) {
    case 'LOADED':
      // The answers already in the phone's log (the screen was left and opened again).
      return { ...asker(s.needed, e.approved), rejected: [...e.rejected] }
    case 'SCAN':
      return s.phase === 'showing' ? { ...s, phase: 'scanning', note: null, effect: 'scan' } : s
    case 'CANCELLED':
      return s.phase === 'scanning' ? { ...s, phase: 'showing', effect: null } : s
    case 'SCANNED':
      return s.phase === 'scanning' ? { ...s, phase: 'checking', scanned: e.frames, effect: 'check' } : s
    case 'REFUSED':
      return s.phase === 'checking' ? { ...s, phase: 'showing', scanned: null, note: e.note, effect: null } : s
    case 'CHECKED': {
      if (s.phase !== 'checking') return s
      if (s.approved.includes(e.personId) || s.rejected.includes(e.personId)) {
        return { ...s, phase: 'showing', scanned: null, note: 'already', effect: null }
      }
      const approved = e.decision === 'approve' ? [...s.approved, e.personId] : s.approved
      const rejected = e.decision === 'reject' ? [...s.rejected, e.personId] : s.rejected
      const done = approved.length >= s.needed
      return { ...s, phase: done ? 'done' : 'showing', approved, rejected, scanned: null, note: null, effect: null }
    }
  }
}

// ---- Her phone --------------------------------------------------------------------------------

export type SignerPhase = 'scanning' | 'reading' | 'deciding' | 'signing' | 'answering' | 'failed'
export type SignerEffect = 'scan' | 'speak' | 'sign' | null

export interface SignerState {
  phase: SignerPhase
  /** The scanned ask's frames, then its line (shown and spoken). */
  scanned: string[] | null
  line: { speak: string; show: string } | null
  decision: 'approve' | 'reject' | null
  reason: string
  answer: string[] | null
  note: string | null
  effect: SignerEffect
}

export type SignerEvent =
  | { type: 'SCANNED'; frames: string[]; line: { speak: string; show: string } }
  | { type: 'CANCELLED' }
  | { type: 'SPOKEN' }
  | { type: 'YES' }
  | { type: 'NO'; reason: string }
  | { type: 'SIGNED'; frames: string[] }
  | { type: 'FAILED'; note: string }
  | { type: 'AGAIN' }

export const signer = (): SignerState => ({
  phase: 'scanning', scanned: null, line: null, decision: null, reason: '', answer: null, note: null, effect: 'scan',
})

export function signerStep(s: SignerState, e: SignerEvent): SignerState {
  switch (e.type) {
    case 'SCANNED':
      return s.phase === 'scanning' ? { ...s, phase: 'reading', scanned: e.frames, line: e.line, effect: 'speak' } : s
    case 'CANCELLED':
      return s.phase === 'scanning' || s.phase === 'signing'
        ? { ...s, phase: s.phase === 'signing' ? 'deciding' : 'failed', note: 'cancelled', effect: null } : s
    case 'SPOKEN':
      // Her "haan" counts only after the read-back was spoken or shown in full (section 14).
      return s.phase === 'reading' ? { ...s, phase: 'deciding', effect: null } : s
    case 'YES':
      return s.phase === 'deciding' ? { ...s, phase: 'signing', decision: 'approve', reason: '', effect: 'sign' } : s
    case 'NO':
      if (s.phase !== 'deciding') return s
      if (!e.reason.trim()) return { ...s, note: 'reason_needed' }
      return { ...s, phase: 'signing', decision: 'reject', reason: e.reason.trim(), note: null, effect: 'sign' }
    case 'SIGNED':
      return s.phase === 'signing' ? { ...s, phase: 'answering', answer: e.frames, effect: null } : s
    case 'FAILED':
      return { ...s, phase: 'failed', note: e.note, effect: null }
    case 'AGAIN':
      return signer()
  }
}
