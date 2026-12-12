// The app's own Android plugins (android/app/src/main/java/in/onera/lekhasakhi/plugins), as
// Capacitor sees them. Only the wrappers in this folder use them; in a browser they are absent
// and every call fails, so nothing here runs unless app/mode says this is the Android app.
import { registerPlugin } from '@capacitor/core'
import type { SqlValue, Statement } from './db'

export interface DeviceKeyPlugin {
  ensure(): Promise<{ publicKey: string }>
  /** data is base64url; the plugin itself refuses any prefix but the two. */
  sign(options: { prefix: string; data: string }): Promise<{ signature: string }>
  forget(): Promise<void>
}

/** The only names the web code may keep (the database key stays in Java). */
export type SecureName = 'session'

export interface SecureStorePlugin {
  get(options: { key: SecureName }): Promise<{ value: string | null }>
  set(options: { key: SecureName; value: string }): Promise<void>
  remove(options: { key: SecureName }): Promise<void>
}

export interface LocalDbPlugin {
  run(options: { statements: Statement[] }): Promise<void>
  all(options: { sql: string; params?: SqlValue[] }): Promise<{ rows: Record<string, SqlValue>[] }>
  destroy(): Promise<void>
}

export interface QrScannerPlugin {
  /** Every frame of one payload (offline/qrFrames.ts), or cancelled. */
  scan(options: { prompt: string }): Promise<{ frames: string[]; cancelled: boolean }>
}

export interface PasskeysPlugin {
  /** Credential Manager: requestJson is WebAuthn's options as JSON; responseJson the credential. */
  create(options: { requestJson: string }): Promise<{ responseJson: string; cancelled: boolean }>
  get(options: { requestJson: string }): Promise<{ responseJson: string; cancelled: boolean }>
}

export interface SpeechPlugin {
  voices(): Promise<{ ready: boolean; engine?: string; voices: Array<{ id: string; lang: string; quality: number }> }>
  speak(opts: { text: string; voice: string; rate?: number }): Promise<{ spoken: boolean }>
  stop(): Promise<void>
  installVoice(): Promise<void>
}

export interface ListenPlugin {
  available(): Promise<{ available: boolean; onDevice: boolean; microphone: boolean }>
  /** One utterance in Hindi, preferring the on-device model. */
  listen(opts: { preferOffline?: boolean }): Promise<{ alternatives: Array<{ text: string; confidence: number }>; error?: string }>
  finish(): Promise<void>
  stop(): Promise<void>
  /** The offline Hindi pack for listening (Android 13 and later). */
  offlinePack(): Promise<{ state: 'installed' | 'pending' | 'available' | 'unsupported' | 'unknown'; error?: string }>
  /** Download it: "installed", "scheduled" (later, on Wi-Fi) or an error name. */
  downloadOfflinePack(): Promise<{ state: string }>
  addListener(event: 'partial', cb: (e: { text: string }) => void): Promise<{ remove: () => Promise<void> }>
  addListener(event: 'packProgress', cb: (e: { percent: number }) => void): Promise<{ remove: () => Promise<void> }>
}

export interface FilesPlugin {
  /** A report as base64; Java keeps it in the app's cache and opens the phone's viewer or share sheet. */
  open(opts: { name: string; mime: 'application/pdf' | 'text/csv' | 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'; data: string }): Promise<{ opened: boolean }>
}

export const DeviceKeyNative = registerPlugin<DeviceKeyPlugin>('DeviceKey')
export const FilesNative = registerPlugin<FilesPlugin>('Files')
export const ListenNative = registerPlugin<ListenPlugin>('Listen')
export const QrScannerNative = registerPlugin<QrScannerPlugin>('QrScanner')
export const PasskeysNative = registerPlugin<PasskeysPlugin>('Passkeys')
export const SecureStoreNative = registerPlugin<SecureStorePlugin>('SecureStore')
export const SpeechNative = registerPlugin<SpeechPlugin>('Speech')
export const LocalDbNative = registerPlugin<LocalDbPlugin>('LocalDb')
