// "Hisaab jaanchiye" (section 7): proves the hash chain, seals, and signatures check out.
import { ShieldAlert, ShieldCheck } from 'lucide-react'
import { useState } from 'react'
import * as books from '../store/console/books'
import type { BooksCheck } from '../store/types'
import { ApiError } from '../store/types'
import type { Speaker } from '../voice/types'
import { Button, Card, ErrorNote } from './ui'
import { t as tt } from '../i18n'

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
    <Card className="space-y-3.5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-[1.25rem] font-semibold text-ink">{tt('Hisaab jaanchiye')}</h2>
          <p className="text-[0.9375rem] text-ink-soft">{tt('Har entry, har muhar aur har angoothe ki dobara jaanch.')}</p>
        </div>
        <Button icon={ShieldCheck} disabled={busy} onClick={() => void check()}>
          {busy ? tt('Jaanch rahe hain…') : tt('Hisaab jaanchiye')}
        </Button>
      </div>

      {result && (
        <div
          className={`animate-pop flex items-start gap-3 rounded-2xl border-2 p-4 ${
            result.ok
              ? 'border-in bg-in-soft text-in'
              : 'border-out bg-out-soft text-out'
          }`}
        >
          {result.ok ? (
            <ShieldCheck className="size-8 shrink-0" aria-hidden />
          ) : (
            <ShieldAlert className="size-8 shrink-0" aria-hidden />
          )}
          <div className="min-w-0">
            <p className="text-[1.125rem] font-bold">{result.line.show}</p>
            {result.line.speak && (
              <p lang="hi" className="mt-1 text-[0.9375rem] text-ink">{result.line.speak}</p>
            )}
          </div>
        </div>
      )}
      <ErrorNote>{error}</ErrorNote>
    </Card>
  )
}
