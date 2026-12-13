// Accessible confirmation modal (for leaving with unsaved words or non-money actions — NEVER for deleting money).
import { AlertTriangle, X } from 'lucide-react'
import { Button } from './ui'
import { t as tt } from '../i18n'

export function ConfirmDialog({
  open,
  title,
  message,
  confirmLabel = 'Haan, aage badhein',
  cancelLabel = 'Rehne dijiye',
  tone = 'primary',
  onConfirm,
  onCancel,
}: {
  open: boolean
  title: string
  message: string
  confirmLabel?: string
  cancelLabel?: string
  tone?: 'primary' | 'danger'
  onConfirm: () => void
  onCancel: () => void
}) {
  if (!open) return null
  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="confirm-dialog-title"
      className="fixed inset-0 z-50 flex items-end justify-center bg-ink/40 p-4 sm:items-center"
    >
      <button type="button" tabIndex={-1} aria-label={tt('Band')} className="absolute inset-0 cursor-default" onClick={onCancel} />
      <div
        className="relative w-full max-w-md animate-pop space-y-4 rounded-[1.25rem] border border-line bg-surface p-5 shadow-xl"
      >
        <div className="flex items-start gap-3">
          <span className={`flex size-11 shrink-0 items-center justify-center rounded-2xl ${tone === 'danger' ? 'bg-out-soft text-out' : 'bg-turmeric-soft text-ink'}`}>
            <AlertTriangle className="size-5" aria-hidden />
          </span>
          <div className="min-w-0 flex-1">
            <h2 id="confirm-dialog-title" className="text-[1.25rem] font-semibold text-ink">{tt(title)}</h2>
            <p className="mt-1 text-[1rem] text-ink-soft">{message}</p>
          </div>
          <button
            type="button"
            onClick={onCancel}
            aria-label={tt('Band karein')}
            className="flex size-10 shrink-0 items-center justify-center rounded-full text-ink-soft hover:bg-sage/50"
          >
            <X className="size-5" aria-hidden />
          </button>
        </div>
        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
          <Button kind={tone === 'danger' ? 'no' : 'primary'} onClick={onConfirm}>{tt(confirmLabel)}</Button>
          <Button kind="secondary" onClick={onCancel}>{tt(cancelLabel)}</Button>
        </div>
      </div>
    </div>
  )
}
