// Her language, for the server too: every request says which language the phone speaks, so the
// lines the server writes (read-backs, reasons, Sakhi's answers) come in the same one.
import { languageFrom } from '../api/client'
import { setLanguage, type Language } from '../voice/preferences'
import { phoneLanguages, speakingLanguage } from '../voice/readback'

export function speakHerLanguage(): void {
  languageFrom(speakingLanguage)
}

/** The languages this phone can speak, and whether each is ready (its phrases are on the phone). */
export function languages(): { code: Language; ready: boolean }[] {
  const ready = new Set(phoneLanguages())
  return (['hi', 'mr'] as Language[]).map((code) => ({ code, ready: ready.has(code) }))
}

export function chooseLanguage(lang: Language): void {
  setLanguage(lang)
}
