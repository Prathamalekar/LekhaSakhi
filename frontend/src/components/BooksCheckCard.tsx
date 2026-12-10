// "Hisaab jaanchiye": anyone can ask the app to prove the books are as they were written.
import { ShieldAlert, ShieldCheck } from 'lucide-react'
import { useState } from 'react'
import * as books from '../store/console/books'
import { ApiError } from '../store/types'
import type { BooksCheck } from '../store/types'
import type { Speaker } from '../voice/types'
import { Button, Card, ErrorNote } from './ui'

export function BooksCheckCard({ speaker }: { speaker: Speaker }) {
  const [result, setResult] = useState<BooksCheck | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function check() {
    setBusy(true)
    setError(null)
    try {
      const r = await books.check()
      setResult(r)
      void speaker.speak(r.line)
    } catch (err) {
      setError(err instanceof ApiError ? err.show : 'Server se baat nahi ho paayi.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-stone-900">Hisaab jaanchiye</h2>
          <p className="text-stone-600">Har entry, har muhar aur har angoothe ki dobara jaanch.</p>
        </div>
        <Button icon={ShieldCheck} disabled={busy} onClick={() => void check()}>{busy ? 'Jaanch rahe hain…' : 'Hisaab jaanchiye'}</Button>
      </div>
      {result && (
        <div className={`animate-pop flex items-start gap-3 rounded-2xl p-4 ring-2 ${result.ok ? 'bg-emerald-50 text-emerald-950 ring-emerald-400' : 'bg-rose-50 text-rose-950 ring-rose-400'}`}>
          {result.ok ? <ShieldCheck className="size-8 shrink-0 text-emerald-600" aria-hidden /> : <ShieldAlert className="size-8 shrink-0 text-rose-600" aria-hidden />}
          <div>
            <p className="text-xl font-bold">{result.line.show}</p>
            <p lang="hi" className="text-stone-600">{result.line.speak}</p>
          </div>
        </div>
      )}
      <ErrorNote>{error}</ErrorNote>
    </Card>
  )
}
