import { TriangleAlert } from 'lucide-react'
import { t as tt } from '../i18n'

export function StatusBanner({ messages }: { messages: string[] }) {
  if (!messages.length) return null
  return (
    <div role="status" className="animate-fade-up space-y-2 rounded-2xl border border-turmeric/50 bg-turmeric-soft px-4 py-3.5 text-[0.9375rem] text-ink">
      {messages.map((m) => (
        <p key={m} className="flex items-start gap-2.5">
          <TriangleAlert className="mt-0.5 size-5 shrink-0 text-ink" aria-hidden />
          <span>{tt(m)}</span>
        </p>
      ))}
    </div>
  )
}
