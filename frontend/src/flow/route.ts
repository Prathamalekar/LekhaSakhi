// Her sentence -> the screen it asks for (pure: no I/O). Three deciders, best first:
// online, the server's Gemini (store/route); offline, the phone's own small model, which compares
// her sentence with the examples below (nearest); and always, the keyword rules (byKeywords).
// Only a place is chosen. An amount she said is heard by our own parser (voice/parse), shown on the
// screen it opens, read back by the server, and counts only after her "haan" (rule 2).

export const PLACES = ['khata', 'loan', 'loan_request', 'goals', 'schemes', 'income', 'approvals', 'scan', 'privacy', 'settings',
  'call', 'passbook', 'group', 'members', 'ledger', 'meeting', 'attendance', 'meeting_loan', 'group_money', 'turn',
  'federation', 'help'] as const
export type Place = typeof PLACES[number]

/** What she might say for each place, in the words the phone's recognizer writes (Devanagari) and
 *  as typed (Hinglish). The offline model is compared against these. */
export const EXAMPLES: Record<Place, string[]> = {
  khata: ['मेरी बचत कितनी है', 'मेरा खाता दिखाओ', 'मेरे कितने पैसे जमा हैं', 'मेरा हिसाब बताओ', 'मेरी जमा राशि', 'बचत सुनाओ',
    'मेरे खाते में क्या है',
    'meri bachat kitni hai', 'mera khata dikhao', 'mera hisaab batao'],
  loan: ['मेरा लोन कितना बाकी है', 'अगली किस्त कब है', 'मेरा कर्ज़ कितना बचा है', 'किस्त कितनी देनी है', 'मेरे लोन का हिसाब',
    'कितना लोन चुकाना बाकी है', 'मेरा लोन दिखाओ',
    'mera loan kitna baaki hai', 'agli kisht kab hai', 'kitni kisht bachi hai'],
  loan_request: ['मुझे लोन चाहिए', 'मुझे पाँच हज़ार का लोन चाहिए', 'कर्ज़ लेना है', 'मुझे पैसे उधार चाहिए', 'लोन की अर्ज़ी देनी है',
    'नया लोन लेना है', 'काम के लिए पैसे चाहिए', 'इलाज के लिए पैसा चाहिए', 'mujhe loan chahiye', 'naya loan lena hai',
    'loan ke liye arzi deni hai'],
  goals: ['मेरे लक्ष्य दिखाओ', 'बेटी की पढ़ाई के लिए बचत करनी है', 'मेरा गुल्लक', 'घर के लिए पैसे जोड़ने हैं', 'लक्ष्य कितना पूरा हुआ',
    'मुझे बचत का लक्ष्य रखना है', 'mere lakshya', 'beti ki padhai ke liye bachat', 'gullak dikhao'],
  schemes: ['कौन सी सरकारी योजना मिल सकती है', 'बीमा करवाना है', 'पेंशन योजना बताओ', 'सुकन्या योजना', 'जीवन ज्योति बीमा',
    'मेरे लिए योजनाएँ', 'sarkari yojana', 'bima karwana hai', 'pension yojana'],
  income: ['मेरी कमाई लिखो', 'आज दूध से पाँच सौ की कमाई हुई', 'खर्च लिखना है', 'मेरी आमदनी कितनी हुई', 'बकरी बेचकर पैसे मिले',
    'धंधे का हिसाब', 'meri kamaai', 'aaj ki kamaai likho', 'kharcha likhna hai'],
  settings: ['आवाज़ धीरे करो', 'भाषा बदलनी है', 'अक्षर बड़े करो', 'सेटिंग खोलो', 'मराठी में बोलो', 'awaaz dheere karo', 'bhasha badlo'],
  members: ['समूह के सदस्य दिखाओ', 'सदस्यों की सूची', 'नया सदस्य जोड़ना है', 'sadasya dikhao', 'members ki list'],
  ledger: ['समूह की बही दिखाओ', 'लेजर खोलो', 'आज का कुल जमा', 'bahi khata dikhao', 'ledger kholo'],
  meeting: ['मीटिंग शुरू करो', 'बैठक शुरू करनी है', 'आज की बैठक', 'meeting shuru karo', 'baithak shuru karo'],
  attendance: ['हाज़िरी लगाओ', 'सब आई हैं', 'गीता नहीं आई', 'कौन कौन आई है', 'haazri lagao', 'sab aayi hain'],
  meeting_loan: ['सुनीता को दस हज़ार का लोन चाहिए', 'रेखा ने लोन माँगा है', 'sunita ko loan chahiye', 'rekha ne loan maanga'],
  group_money: ['दो हज़ार बैंक में जमा किए', 'बैंक से पैसे निकाले', 'वीओ की किस्त भरी', 'bank mein jama kiye', 'bank se nikale'],
  turn: ['सीता की बारी', 'अगली बारी गीता की', 'sita ki baari', 'geeta ki baari'],
  approvals: ['मुझे क्या मंज़ूर करना है', 'साइन करना है', 'कौन सा प्रस्ताव बाकी है', 'मंज़ूरी देनी है', 'हाँ या ना देना है',
    'मुझसे किस बात पर पूछा गया है', 'अंगूठा लगाना है',
    'manzoori deni hai', 'sign karna hai'],
  scan: ['क्यूआर कोड स्कैन करना है', 'बिना इंटरनेट के मंज़ूरी देनी है', 'समूह के फ़ोन का कोड पढ़ो', 'qr scan karo', 'code scan karna hai'],
  privacy: ['मेरी सहमति', 'मेरी जानकारी कौन देखता है', 'सहमति वापस लेनी है', 'मेरा डेटा', 'मेरी जानकारी मिटा दो', 'मेरी सहमति दिखाओ',
    'मेरी निजी बातें कौन देखता है', 'meri jaankari', 'sahmati wapas leni hai'],
  call: ['मुझे फ़ोन करके बताओ', 'कॉल करो', 'फ़ोन पर मेरा हिसाब सुनाओ', 'मुझे कॉल करके बचत बताओ', 'call karke batao', 'phone par sunao'],
  passbook: ['मेरी पासबुक दिखाओ', 'पासबुक चाहिए', 'पासबुक की पर्ची निकालो', 'passbook nikalo', 'passbook dikhao'],
  group: ['समूह संभालना है', 'समूह का हिसाब देखना है', 'samooh ka hisaab', 'samooh sambhaliye'],
  federation: ['ग्राम संगठन खोलो', 'सारे समूहों का हाल', 'वीओ की रिपोर्ट', 'सीआईएफ की माँग देखो', 'gram sangathan kholo',
    'VO ka haal', 'CIF dekho'],
  help: ['मदद चाहिए', 'यह कैसे चलाते हैं', 'समझ नहीं आया', 'मुझे नहीं पता क्या करूँ', 'madad karo', 'samajh nahi aaya'],
}

/** Lower case, no nukta (ज़ = ज), chandrabindu as anusvara (हाँ = हां), no punctuation: the
 *  recognizer is not consistent about these. */
export function plain(text: string): string {
  return text.normalize('NFD').replace(/़/g, '').replace(/ँ/g, 'ं').normalize('NFC').toLowerCase()
    .replace(/[^\p{L}\p{M}\p{N}\s]/gu, ' ').replace(/\s+/g, ' ').trim()
}

// Word stems per place, most specific first: "loan chahiye" asks for one, "loan" alone looks at hers.
const WORDS: [Place, RegExp][] = [
  ['loan_request', /(लोन|कर्ज|उधार|loan|karz|udhaar|udhar).*(चाहिए|लेना|लेनी|अर्जी|मांग|मिल सकता|दिला|दे दो|chahiye|chaahiye|lena|leni|arzi|maang|dila|de do)|(चाहिए|लेना|chahiye|lena).*(लोन|कर्ज|उधार|loan|karz|udhaar)|(\d|सौ|हजार|लाख|पैसा|पैसे|sau|hazaar|hazar|lakh|paisa|paise).*(चाहिए|chahiye)/],
  ['passbook', /पासबुक|पर्ची|passbook|parchi/],
  ['goals', /लक्ष्य|गुल्लक|पढाई के लिए|lakshya|gullak|goal/],
  ['schemes', /योजना|योजनाए|बीमा|पेंशन|सुकन्या|yojana|bima|pension|insurance|sukanya/],
  ['income', /कमाई|आमदनी|खर्च|धंधे|धंधा|kamaai|kamai|aamdani|kharch|dhandha|dhande/],
  ['settings', /आवाज|भाषा|अक्षर|सेटिंग|मराठी|awaaz|aawaz|bhasha|setting|marathi/],
  ['call', /कॉल|काल|फोन कर|फोन पर|call|phone kar|phone par/],
  ['scan', /क्यूआर|स्कैन|\bqr\b|scan|कोड पढ/],
  ['approvals', /मंजूर|मंजूरी|साइन|प्रस्ताव|अंगूठा|हां बोल|हां या|manzoor|manjoor|sign|prastav|angootha/],
  ['privacy', /सहमति|जानकारी|डेटा|प्राइवेसी|निजी|sahmati|jaankari|privacy|data/],
  ['loan', /लोन|कर्ज|किस्त|किश्त|loan|karz|kisht|kist/],
  ['federation', /संगठन|समूहों|वीओ|सीआईएफ|सी आई एफ|sangathan|samoohon|\bvo\b|\bcif\b|federation/],
  ['meeting', /मीटिंग|बैठक|meeting|baithak/],
  ['members', /सदस्य|members|sadasya/],
  ['ledger', /बही|लेजर|ledger|bahi/],
  ['group', /समूह|सबका|सबकी|samooh|sabka|sabki/],
  ['khata', /बचत|खात|जमा|हिसाब|पैसे|पैसा|रुपए|रुपये|bachat|khata|khate|jama|hisaab|hisab|paise|paisa/],
  ['help', /मदद|समझ|कैसे|पता नहीं|madad|samajh|kaise|help/],
]

/** The keyword rules: the first place whose words appear, if she may use it (a sentence asking for a
 *  screen she cannot open is not understood, rather than sent somewhere else). Offline they
 *  go first (on held-out sentences they were right more often than the model); the model decides
 *  only the sentences with none of these words. */
export function byKeywords(text: string, allowed: readonly Place[] = PLACES): Place | null {
  const t = plain(text)
  if (!t) return null
  const found = WORDS.find(([, words]) => words.test(t))?.[0] ?? null
  return found && allowed.includes(found) ? found : null
}

/** Cosine of two unit vectors (the model's embeddings are normalised). */
export function cosine(a: ArrayLike<number>, b: ArrayLike<number>): number {
  let s = 0
  for (let i = 0; i < a.length; i++) s += a[i] * b[i]
  return s
}

export interface Example { place: Place; vector: ArrayLike<number> }

/** Below this the model's nearest example is too far to trust. */
export const SURE = 0.55
/** With no keyword to go on, the model's answer is taken from here (held-out sentences scored 0.4 to 0.6). */
export const MODEL_ALONE = 0.4

/** The model's choice: the place whose best example is closest, if close enough and she may use it. */
export function nearest(vector: ArrayLike<number>, examples: Example[], allowed: readonly Place[] = PLACES,
  sure = SURE): { place: Place; score: number } | null {
  const best = new Map<Place, number>()
  for (const e of examples) {
    const s = cosine(vector, e.vector)
    if (s > (best.get(e.place) ?? -1)) best.set(e.place, s)
  }
  let top: { place: Place; score: number } | null = null
  for (const [place, score] of best) if (!top || score > top.score) top = { place, score }
  return top && top.score >= sure && allowed.includes(top.place) ? top : null
}

/** Every example with its place, in a fixed order (the model embeds them once). */
export function allExamples(): { place: Place; text: string }[] {
  return PLACES.flatMap((place) => EXAMPLES[place].map((text) => ({ place, text })))
}

/** Offline: the keyword rules, then the model's nearest example if it is sure enough. */
export function chooseOffline(text: string, vector: ArrayLike<number> | null, examples: Example[],
  allowed: readonly Place[] = PLACES): { place: Place; by: 'rules' | 'model' } | null {
  const ruled = byKeywords(text, allowed)
  if (ruled) return { place: ruled, by: 'rules' }
  const near = vector ? nearest(vector, examples, allowed, MODEL_ALONE) : null
  return near ? { place: near.place, by: 'model' } : null
}
