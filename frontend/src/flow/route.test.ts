import { describe, expect, it } from 'vitest'
import { EXAMPLES, PLACES, byKeywords, chooseOffline, nearest, plain, type Example } from './route'

describe('her sentence -> a screen, with no internet', () => {
  it('reads the recognizer\'s spellings alike', () => {
    expect(plain('हाँ, क़र्ज़ चाहिए!')).toBe(plain('हां कर्ज चाहिए'))
  })

  it.each([
    ['मुझे पाँच हज़ार का लोन चाहिए', 'loan_request'],
    ['mujhe loan chahiye', 'loan_request'],
    ['बेटी की पढ़ाई के लिए पैसा चाहिए', 'loan_request'],
    ['लोन कितना बचा', 'loan'],
    ['अगली किस्त कब है', 'loan'],
    ['मेरे खाते में कितने रुपए हैं', 'khata'],
    ['मुझे कहाँ अंगूठा लगाना है', 'approvals'],
    ['पासबुक भेजो', 'passbook'],
    ['मुझे कॉल कर दो', 'call'],
    ['आज की बैठक चालू करो', 'meeting'],
    ['ग्राम संगठन का हाल दिखाओ', 'federation'],
    ['CIF ki maang dekho', 'federation'],
    ['सारे समूहों की बैठक कब हुई', 'federation'],
    ['बेटी की पढ़ाई के लिए बचत करनी है', 'goals'],
    ['मेरा गुल्लक दिखाओ', 'goals'],
    ['बीमा करवाना है', 'schemes'],
    ['pension yojana batao', 'schemes'],
    ['आज दूध से पाँच सौ की कमाई हुई', 'income'],
    ['आवाज़ धीरे करो', 'settings'],
    ['सदस्यों की सूची', 'members'],
    ['बही खोलो', 'ledger'],
    ['समूह संभालना है', 'group'],
    ['QR कोड', 'scan'],
    ['सहमति देखनी है', 'privacy'],
    ['मदद चाहिए', 'help'],
  ])('%s -> %s', (text, place) => {
    expect(byKeywords(text)).toBe(place)
  })

  it('opens only the places she may use, and never another in their place', () => {
    expect(byKeywords('मीटिंग शुरू करो', ['khata', 'loan'])).toBeNull()
    expect(byKeywords('बेटी की पढ़ाई के लिए रुपये उधार दिला दो', ['khata', 'loan'])).toBeNull()   // not her khata
    expect(byKeywords('')).toBeNull()
  })

  it('every place has examples for the model', () => {
    for (const place of PLACES) expect(EXAMPLES[place].length).toBeGreaterThan(3)
  })

  const examples: Example[] = [
    { place: 'khata', vector: [1, 0, 0] },
    { place: 'loan', vector: [0, 1, 0] },
    { place: 'group', vector: [0, 0, 1] },
  ]

  it('the model picks the closest example, if close enough and allowed', () => {
    expect(nearest([0.9, 0.436, 0], examples)?.place).toBe('khata')
    expect(nearest([0.9, 0.436, 0], examples, ['loan'])).toBeNull()       // closest is khata, which she may not open
    expect(nearest([0, 0, 1], examples, ['khata', 'loan'])).toBeNull()
    expect(nearest([0.6, 0.8, 0], examples, ['loan'])?.place).toBe('loan')
  })

  it('keywords first; the model only when no keyword matched', () => {
    expect(chooseOffline('मेरा लोन', [1, 0, 0], examples)).toEqual({ place: 'loan', by: 'rules' })
    expect(chooseOffline('कुछ और बात', [1, 0, 0], examples)).toEqual({ place: 'khata', by: 'model' })
    expect(chooseOffline('कुछ और बात', null, examples)).toBeNull()
  })
})
