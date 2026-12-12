// One speaker and one listener for her own phone's screens and the Sakhi button.
import { createPhoneListener, createSpeaker } from '../store/speech'
import { createBrowserListener } from '../voice/browserListener'

export const speaker = createSpeaker()
// Android's own recognizer on the phone; the browser's, where it has one, for testing on a computer.
export const listener = createPhoneListener() ?? createBrowserListener('hi-IN')
