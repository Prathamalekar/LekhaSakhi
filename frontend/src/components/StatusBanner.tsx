import { TriangleAlert } from 'lucide-react'

export function StatusBanner({ messages }: { messages: string[] }) {
  if (!messages.length) return null
  return (
    <div role="status" className="animate-fade-up space-y-1.5 rounded-2xl bg-amber-50 px-4 py-3 text-amber-950 ring-1 ring-amber-200">
      {messages.map((m) => (
        <p key={m} className="flex items-start gap-2"><TriangleAlert className="mt-0.5 size-5 shrink-0 text-amber-600" aria-hidden /> {m}</p>
      ))}
    </div>
  )
}
