// The browser's camera reading QR codes (the admin's screen on a laptop or an iPhone): the back
// camera where there is one, a frame every ~120 ms, read by the browser's own BarcodeDetector where
// it has one (Chrome), and by jsQR when it has none or found nothing. A laptop's front camera is
// shown mirrored, so moving the phone left moves it left on the screen; what is read is the
// camera's own picture.
// Each text read goes to onText; the caller decides what it is.
import jsQR from 'jsqr'
import { useEffect, useRef, useState } from 'react'
import { ErrorNote } from './ui'
import { t as tt } from '../i18n'

interface Detector { detect: (source: CanvasImageSource) => Promise<{ rawValue: string }[]> }
type DetectorClass = new (opts: { formats: string[] }) => Detector

function nativeDetector(): Detector | null {
  const D = (globalThis as { BarcodeDetector?: DetectorClass }).BarcodeDetector
  try {
    return D ? new D({ formats: ['qr_code'] }) : null
  } catch {
    return null
  }
}

/** The detector's answer, or none after a second, so one stuck answer never stops the camera. */
function withinASecond(read: Promise<{ rawValue: string }[]>): Promise<{ rawValue: string }[]> {
  return Promise.race([read.catch(() => []), new Promise<[]>((resolve) => { setTimeout(() => resolve([]), 1000) })])
}

export function QrCamera({ onText, label }: { onText: (text: string) => void; label: string }) {
  const video = useRef<HTMLVideoElement>(null)
  const seen = useRef(onText)
  const [problem, setProblem] = useState<string | null>(null)
  const [mirrored, setMirrored] = useState(false)
  useEffect(() => { seen.current = onText }, [onText])

  useEffect(() => {
    let stream: MediaStream | null = null
    let timer = 0
    let stopped = false
    const canvas = document.createElement('canvas')
    const ctx = canvas.getContext('2d', { willReadFrequently: true })
    const detector = nativeDetector()

    async function tick() {
      const v = video.current
      if (stopped || !v || !ctx) return
      if (v.readyState >= 2 && v.videoWidth > 0) {
        try {
          // One still picture per try: the detector reads the canvas, never the video itself (on a
          // Mac its answer for a playing video can stop coming), and jsQR reads the same pixels.
          const scale = Math.min(1, 1920 / Math.max(v.videoWidth, v.videoHeight))
          canvas.width = Math.round(v.videoWidth * scale)
          canvas.height = Math.round(v.videoHeight * scale)
          ctx.drawImage(v, 0, 0, canvas.width, canvas.height)
          const found = detector ? await withinASecond(detector.detect(canvas)) : []
          for (const code of found) seen.current(code.rawValue)
          if (found.length === 0) {
            const img = ctx.getImageData(0, 0, canvas.width, canvas.height)
            const code = jsQR(img.data, img.width, img.height, { inversionAttempts: 'dontInvert' })
            if (code?.data) seen.current(code.data)
          }
        } catch {
          // one unreadable frame: try the next
        }
      }
      if (!stopped) timer = window.setTimeout(() => void tick(), 120)
    }

    async function start() {
      if (!navigator.mediaDevices?.getUserMedia) {
        setProblem('Is browser mein camera nahi khulta. https wala page kholiye.')
        return
      }
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: 'environment', width: { ideal: 1920 }, height: { ideal: 1080 } }, audio: false,
        })
        if (stopped) { stream.getTracks().forEach((t) => t.stop()); return }
        setMirrored(stream.getVideoTracks()[0]?.getSettings().facingMode !== 'environment')
        const v = video.current
        if (!v) return
        v.srcObject = stream
        await v.play()
        void tick()
      } catch {
        setProblem('Camera nahi khula. Browser ko camera ki anumati dijiye.')
      }
    }

    void start()
    return () => {
      stopped = true
      window.clearTimeout(timer)
      stream?.getTracks().forEach((t) => t.stop())
    }
  }, [])

  return (
    <figure className="mx-auto w-full max-w-md">
      <video ref={video} muted playsInline aria-label={tt(label)}
        className={`aspect-square w-full rounded-2xl border border-line bg-ink object-cover ${mirrored ? '-scale-x-100' : ''}`} />
      {problem && <figcaption className="mt-2"><ErrorNote>{tt(problem)}</ErrorNote></figcaption>}
    </figure>
  )
}
