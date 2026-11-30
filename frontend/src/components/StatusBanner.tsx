export function StatusBanner({ messages }: { messages: string[] }) {
  if (!messages.length) return null
  return (
    <div role="status" className="space-y-1 rounded-2xl border border-amber-300 bg-amber-100 px-4 py-3 text-amber-950">
      {messages.map((m) => <p key={m}>⚠️ {m}</p>)}
    </div>
  )
}
