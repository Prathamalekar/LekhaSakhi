import { useEffect, useState } from 'react'

export default function App() {
  const [status, setStatus] = useState('checking…')
  useEffect(() => {
    fetch('/api/health')
      .then((r) => r.json())
      .then((d) => setStatus(d.status))
      .catch(() => setStatus('server not reachable'))
  }, [])
  return (
    <main className="min-h-screen grid place-items-center bg-amber-50">
      <div className="text-center">
        <h1 className="text-4xl font-bold">Bolti Bahi</h1>
        <p className="mt-4 text-lg">Server: {status}</p>
      </div>
    </main>
  )
}