// A file the server made (a report PDF, the meeting CSV). On the Android app it opens in the
// phone's own viewer or share sheet (native/plugins Files); in a browser it is saved.
import { FilesNative } from '../native/plugins'
import { onAndroid } from '../native/platform'

type Mime = 'application/pdf' | 'text/csv' | 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'

/** The bytes as base64, a piece at a time (a long string of arguments overflows the stack). */
export async function base64Of(blob: Blob): Promise<string> {
  const bytes = new Uint8Array(await blob.arrayBuffer())
  let text = ''
  for (let i = 0; i < bytes.length; i += 0x8000) text += String.fromCharCode(...bytes.subarray(i, i + 0x8000))
  return btoa(text)
}

function saveInBrowser(blob: Blob, name: string): void {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = name
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

/** Open (phone) or save (browser) one file. */
export async function keepFile(blob: Blob, name: string): Promise<void> {
  const mime: Mime = name.endsWith('.csv') ? 'text/csv' : name.endsWith('.xlsx') ? 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' : 'application/pdf'
  if (onAndroid()) {
    await FilesNative.open({ name, mime, data: await base64Of(blob) })
    return
  }
  saveInBrowser(blob, name)
}
