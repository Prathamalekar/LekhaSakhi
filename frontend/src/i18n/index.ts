// What the screens show, in the language she picks: English by default, Hindi (Devanagari) at a
// tap, and any other language by adding one JSON file next to these (mr.json for Marathi), with no
// code change. A text's key is the words written in the code today; each language file maps that
// key to its own words. A key a language does not have yet is shown as written, never as a blank.
//
// What she hears is not this: the spoken lines come from the phrase files (voice/), in her voice
// language. Only what is shown changes here.
import { useSyncExternalStore } from 'react'

export type Dictionary = Record<string, string>

/** One language: its code, its own name (for the switch), and its words. */
export interface Language {
  code: string
  name: string
  words: Dictionary
}

const FILES = import.meta.glob<Dictionary>('./*.json', { eager: true, import: 'default' })
const NAMES: Record<string, string> = { en: 'English', hi: 'हिंदी', mr: 'मराठी' }
const STORE_KEY = 'lekhasakhi.uiLanguage'

/** The language state and lookups. One instance (i18n) for the app; tests may make their own. */
export class Translator {
  private languages = new Map<string, Language>()
  private current: string
  private listeners = new Set<() => void>()

  constructor(languages: Language[], initial: string) {
    for (const l of languages) this.languages.set(l.code, l)
    this.current = this.languages.has(initial) ? initial : languages[0]?.code ?? 'en'
  }

  get language(): string { return this.current }

  /** The languages there are files for, in the order shown on the switch. */
  get available(): Language[] { return [...this.languages.values()] }

  setLanguage(code: string): void {
    if (!this.languages.has(code) || code === this.current) return
    this.current = code
    for (const l of this.listeners) l()
  }

  subscribe = (listener: () => void): (() => void) => {
    this.listeners.add(listener)
    return () => { this.listeners.delete(listener) }
  }

  /** The text in the current language. {0}, {1}… are filled from the values, in order. */
  t = (text: string, ...values: Array<string | number>): string => {
    const words = this.languages.get(this.current)?.words[text] ?? text
    return values.length ? words.replace(/\{(\d+)\}/g, (_, i: string) => String(values[Number(i)] ?? '')) : words
  }
}

function saved(): string {
  try {
    return localStorage.getItem(STORE_KEY) ?? 'en'
  } catch {
    return 'en'
  }
}

const ORDER = ['en', 'hi', 'mr']
const languages: Language[] = Object.entries(FILES)
  .map(([file, words]) => { const code = file.replace('./', '').replace('.json', ''); return { code, name: NAMES[code] ?? code, words } })
  .sort((a, b) => (ORDER.indexOf(a.code) + 1 || 99) - (ORDER.indexOf(b.code) + 1 || 99))

export const i18n = new Translator(languages, saved())

/** Shown text in the language picked now. Screens call it while rendering. */
export const t = i18n.t

/** A spoken line as shown: its Devanagari words when Hindi is picked, else its Roman line. */
export function lineText(line: { speak: string; show: string }): string {
  return i18n.language === 'hi' && line.speak ? line.speak : line.show
}

/** Pick the language shown; kept on this phone or browser. */
export function setLanguage(code: string): void {
  i18n.setLanguage(code)
  try {
    localStorage.setItem(STORE_KEY, i18n.language)
  } catch {
    // a private window keeps it for this visit only
  }
  document.documentElement.lang = i18n.language
}

/** The language shown now; a component using it renders again when it changes. The app's root
 *  uses it, so every screen under it renders again in the new language, keeping its state. */
export function useLanguage(): string {
  return useSyncExternalStore(i18n.subscribe, () => i18n.language, () => i18n.language)
}
