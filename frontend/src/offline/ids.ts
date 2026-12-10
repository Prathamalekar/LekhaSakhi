// Ids made on the phone: ULIDs, 26 characters of Crockford base32 (10 for the time in ms, 16 of
// randomness), the same form as the server's core.ids.new_id. An id the phone makes is kept by
// the server, so a turn, a row or a request has one id from the moment she speaks.
const ALPHABET = '0123456789ABCDEFGHJKMNPQRSTVWXYZ'

let lastTime = -1
let lastRandom: number[] = []

function randomDigits(): number[] {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b & 31)
}

/** A new ULID. Within one millisecond the random part counts up, so ids still sort in order. */
export function newId(now = Date.now()): string {
  let random: number[]
  if (now === lastTime) {
    random = [...lastRandom]
    for (let i = random.length - 1; i >= 0; i--) {
      if (random[i] < 31) { random[i]++; break }
      random[i] = 0
    }
  } else {
    random = randomDigits()
  }
  lastTime = now
  lastRandom = random
  let time = ''
  let t = now
  for (let i = 0; i < 10; i++) { time = ALPHABET[t % 32] + time; t = Math.floor(t / 32) }
  return time + random.map((d) => ALPHABET[d]).join('')
}

/** The phone's clock as ISO 8601 with its offset, e.g. 2026-12-10T10:31:02+05:30. */
export function localTime(date = new Date()): string {
  const pad = (n: number) => String(Math.abs(n)).padStart(2, '0')
  const offset = -date.getTimezoneOffset()
  const sign = offset >= 0 ? '+' : '-'
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:`
    + `${pad(date.getMinutes())}:${pad(date.getSeconds())}${sign}${pad(Math.trunc(offset / 60))}:${pad(offset % 60)}`
}

/** Today's date in India (YYYY-MM-DD), as the server's today(): the books keep India time. */
export function indiaToday(now = Date.now()): string {
  return new Date(now + 330 * 60_000).toISOString().slice(0, 10)
}
