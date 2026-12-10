// A button that fetches a file through the store (so the token goes with it) and saves it.
// A plain link cannot carry the token a phone signs in with.
import { useState, type ReactNode } from 'react'

function saveBlob(blob: Blob, name: string): void {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = name
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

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
      saveBlob(await load(), name)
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
