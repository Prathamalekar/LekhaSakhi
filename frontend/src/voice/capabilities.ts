// Checks the browser, secure page, mic permission and Hindi voice, and feeds the status banner.
import { browserListenerAvailable } from './browserListener'

export interface Capabilities {
  recognition: boolean       // Chrome / Edge speech recognition exists
  secure: boolean            // localhost or https: the mic is allowed at all
  mic: 'granted' | 'denied' | 'unknown'
  hindiVoice: string | null
}

export function initialCapabilities(): Capabilities {
  return {
    recognition: browserListenerAvailable(),
    secure: window.isSecureContext,
    mic: 'unknown',
    hindiVoice: null,
  }
}

/** Ask for the mic once, on the Home screen tap, not in the middle of a turn. */
export async function requestMic(): Promise<'granted' | 'denied'> {
  if (!navigator.mediaDevices?.getUserMedia) return 'denied'
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
    stream.getTracks().forEach((t) => t.stop())
    return 'granted'
  } catch {
    return 'denied'
  }
}

export function canListen(c: Capabilities): boolean {
  return c.recognition && c.secure && c.mic !== 'denied'
}

/** Problems to show on the banner, in Roman Hinglish. */
export function problems(c: Capabilities): string[] {
  const out: string[] = []
  if (!c.recognition) out.push('Is browser mein awaaz pehchaan nahi hai. Chrome ya Edge mein kholiye. Tab tak keypad se chalaiye.')
  else if (!c.secure) out.push('Mic ke liye localhost ya https link chahiye.')
  else if (c.mic === 'denied') out.push('Mic ki ijaazat nahi mili. Address bar mein mic allow kijiye, ya keypad se chalaiye.')
  if (c.mic !== 'unknown' && !c.hindiVoice) out.push('Hindi awaaz nahi mili: har line screen par badi likhi aayegi.')
  return out
}
