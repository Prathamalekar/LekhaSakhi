// Honest offline / sync status indicator (section 1 & section 7).
// Never claims "saved" when an item is only local or waiting to send.
import { AlertTriangle, CheckCircle2, Clock, Smartphone, WifiOff, type LucideIcon } from 'lucide-react'
import { t as tt } from '../i18n'

export type SyncState = 'saved_phone' | 'waiting' | 'sent' | 'failed' | 'stale'

const META: Record<SyncState, { label: string; icon: LucideIcon; style: string }> = {
  saved_phone: { label: 'Phone par darj', icon: Smartphone, style: 'bg-sage text-primary-deep' },
  waiting: { label: 'Bhejne ka intezaar', icon: Clock, style: 'bg-turmeric-soft text-ink border border-turmeric/40' },
  sent: { label: 'Server par darj', icon: CheckCircle2, style: 'bg-in-soft text-in' },
  failed: { label: 'Bhej nahi paaye', icon: AlertTriangle, style: 'bg-out-soft text-out' },
  stale: { label: 'Aakhri sync ka hisaab', icon: WifiOff, style: 'bg-turmeric-soft text-ink border border-turmeric/40' },
}

export function SyncBadge({ state, className = '' }: { state: SyncState; className?: string }) {
  const { label, icon: Icon, style } = META[state]
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[0.875rem] font-semibold ${style} ${className}`}>
      <Icon className="size-3.5 shrink-0" aria-hidden />
      <span>{tt(label)}</span>
    </span>
  )
}
