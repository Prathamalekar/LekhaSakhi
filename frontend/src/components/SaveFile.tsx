import { useState, type ReactNode } from 'react'
import { keepFile } from '../store/files'
import { t as tt } from '../i18n'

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
    <button
      type="button"
      disabled={busy}
      onClick={() => void save()}
      className={className}
      title={failed ? tt('File nahi mil paayi. Dobara koshish kijiye.') : undefined}
    >
      {children}
      {failed && <span className="font-bold text-out"> !</span>}
    </button>
  )
}
