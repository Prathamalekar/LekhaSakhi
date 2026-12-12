// Her language and voice settings (Language and voice screen), kept on this phone: how fast the
// voice speaks, how big the text is, and her language. Read at each use, so a change applies at once.

export type TextSize = 'normal' | 'large' | 'larger'
export type Language = 'hi' | 'mr'

export const RATES = [0.75, 0.9, 1.05] as const
export const DEFAULT_RATE = 0.9
const SCALE: Record<TextSize, string> = { normal: '100%', large: '112.5%', larger: '125%' }
const KEY = { rate: 'lekhasakhi.rate', text: 'lekhasakhi.text', language: 'lekhasakhi.language' }

function read(key: string): string | null {
  try { return localStorage.getItem(key) } catch { return null }
}

function write(key: string, value: string): void {
  try { localStorage.setItem(key, value) } catch { /* private mode: this visit only */ }
}

export function speechRate(): number {
  const n = Number(read(KEY.rate))
  return RATES.includes(n as typeof RATES[number]) ? n : DEFAULT_RATE
}

export function setSpeechRate(rate: number): void {
  write(KEY.rate, String(RATES.includes(rate as typeof RATES[number]) ? rate : DEFAULT_RATE))
}

export function textSize(): TextSize {
  const t = read(KEY.text)
  return t === 'large' || t === 'larger' ? t : 'normal'
}

/** Sets the page's base size, so every rem-sized text grows with it. */
export function applyTextSize(size: TextSize = textSize()): void {
  if (typeof document !== 'undefined') document.documentElement.style.fontSize = SCALE[size]
}

export function setTextSize(size: TextSize): void {
  write(KEY.text, size)
  applyTextSize(size)
}

export function language(): Language {
  return read(KEY.language) === 'mr' ? 'mr' : 'hi'
}

export function setLanguage(lang: Language): void {
  write(KEY.language, lang)
}
