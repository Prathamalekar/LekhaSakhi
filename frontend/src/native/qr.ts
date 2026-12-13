// qr.show and qr.scan (section 6). Drawing is plain JS (qrcode-generator, pinned): the QR's dark
// squares as a matrix, which components/QrFrames.tsx draws as SVG. Scanning is the QrScanner
// plugin on Android (CameraX and ML Kit's bundled barcode model, so it works with no network):
// it keeps reading until it has every frame of one payload (offline/qrFrames.ts), then returns them.
import qrcode from 'qrcode-generator'
import { QrScannerNative } from './plugins'

/**
 * The QR's modules, row by row: true is dark. Error correction M by default: a scratched screen
 * still reads. L for frames a laptop's camera reads off a clean phone screen: bigger squares.
 */
export function qrMatrix(text: string, level: 'L' | 'M' = 'M'): boolean[][] {
  const qr = qrcode(0, level)
  qr.addData(text, 'Byte')
  qr.make()
  const n = qr.getModuleCount()
  return Array.from({ length: n }, (_, r) => Array.from({ length: n }, (_, c) => qr.isDark(r, c)))
}

export class ScanCancelled extends Error {
  constructor() {
    super('scan cancelled')
  }
}

/** Open the camera and read every frame of one payload. Refused or closed: ScanCancelled. */
export async function scanFrames(prompt: string): Promise<string[]> {
  const { frames, cancelled } = await QrScannerNative.scan({ prompt })
  if (cancelled || frames.length === 0) throw new ScanCancelled()
  return frames
}
