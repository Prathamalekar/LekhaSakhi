// A button that fetches a file through the store (so the token goes with it) and saves it, or on
// the phone opens it in the phone's own viewer.
// A plain link cannot carry the token a phone signs in with.
import { useState, type ReactNode } from 'react'
import { keepFile } from '../store/files'

export function SaveFile({ load, name, className, children }: {
  load: () => Promise<Blob>
  name: string
  className: string
  children: ReactNode
}) {
  const [busy, setBusy] = useState(false)
  const [failed, setFailed] = useState(false)

  async function save() {
    setBusy(true)
    setFailed(false)
    try {
      await keepFile(await load(), name)
    } catch {
      setFailed(true)
    } finally {
      setBusy(false)
    }
  }

  return (
    <button type="button" disabled={busy} onClick={() => void save()} className={className}
      title={failed ? 'File nahi mil paayi. Dobara koshish kijiye.' : undefined}>
      {children}
      {failed && <span className="text-rose-600"> !</span>}
    </button>
  )
}
